"""Run isolated CPU feasibility measurements using prefetched local model files."""

import argparse
import json
import os
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from .benchmark import MemoryMonitor, score_pages
from .pdf_ingest import render_page

FILES = (
    "form-16-digital.pdf", "interest-certificate-scanned.pdf", "bank-statement-mixed.pdf",
    "ais-rotated.pdf", "turnover-summary-low-quality.pdf",
)
VL_MAX_TOKENS = 80
VL_MAX_SECONDS = 75


def paddle_runner(models: Path):
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
    from paddleocr import PaddleOCR

    detector = "PP-OCRv5_mobile_det"
    recognizer = "en_PP-OCRv5_mobile_rec"
    for name in (detector, recognizer):
        for artifact in ("inference.json", "inference.pdiparams", "inference.yml"):
            if not (models / name / artifact).is_file():
                raise RuntimeError(f"Prefetch the local PaddleOCR artifact {name}/{artifact}.")
    engine = PaddleOCR(
        device="cpu", cpu_threads=2, enable_mkldnn=False,
        use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False,
        text_detection_model_name=detector, text_detection_model_dir=str(models / detector),
        text_recognition_model_name=recognizer, text_recognition_model_dir=str(models / recognizer),
    )

    def run(pdf: Path, page_count: int) -> list[dict]:
        import numpy as np

        pages = []
        data = pdf.read_bytes()
        for page in range(1, page_count + 1):
            with render_page(data, page) as image:
                # PaddleOCR's ndarray contract uses BGR.
                array = np.asarray(image)[:, :, ::-1].copy()
            result = next(iter(engine.predict(array)))
            text = "\n".join(result["rec_texts"])
            pages.append({"text": text, "status": "SUCCESS" if text.strip() else "FAILED", "tables": []})
        return pages

    return run, f"paddleocr/{version('paddleocr')} paddlepaddle/{version('paddlepaddle')} PP-OCRv5 mobile CPU"


def docling_runner(models: Path):
    import rapidocr
    from docling.datamodel.accelerator_options import AcceleratorOptions
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    bundled = Path(rapidocr.__file__).resolve().parent / "models"
    filenames = {"det_model_path": "PP-OCRv6_det_small.onnx", "rec_model_path": "PP-OCRv6_rec_small.onnx",
                 "cls_model_path": "ch_ppocr_mobile_v2.0_cls_mobile.onnx"}
    paths = {key: str(bundled / name) for key, name in filenames.items()}
    if not models.is_dir() or not all(Path(path).is_file() for path in paths.values()):
        raise RuntimeError("Prefetch the Docling artifacts and install RapidOCR with its bundled models.")
    opts = PdfPipelineOptions(artifacts_path=models, enable_remote_services=False, allow_external_plugins=False,
                              accelerator_options=AcceleratorOptions(device="cpu", num_threads=2),
                              document_timeout=180, ocr_options=RapidOcrOptions(backend="onnxruntime", **paths))
    converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})

    def run(pdf: Path, page_count: int) -> list[dict]:
        result = converter.convert(pdf)
        document = result.document
        pages = []
        for number in range(1, page_count + 1):
            text = document.export_to_text(page_no=number)
            tables = []
            for table in document.tables:
                if any(prov.page_no == number for prov in table.prov):
                    tables.append({"rows": [[cell.text for cell in row] for row in table.data.grid]})
            pages.append({"text": text, "status": "SUCCESS" if text.strip() else "FAILED", "tables": tables})
        return pages

    return run, f"docling/{version('docling')} torch/{version('torch')} native + RapidOCR CPU"


def paddle_vl_runner(models: Path):
    import torch
    from transformers import AutoProcessor, PaddleOCRVLForConditionalGeneration

    if not (models / "model.safetensors").is_file():
        raise RuntimeError("Prefetch the pinned local PaddleOCR-VL safetensors checkpoint.")
    torch.set_num_threads(4)
    model = PaddleOCRVLForConditionalGeneration.from_pretrained(
        models, local_files_only=True, use_safetensors=True, dtype=torch.float32,
    ).eval()
    processor = AutoProcessor.from_pretrained(models, local_files_only=True, trust_remote_code=False)

    def run(pdf: Path, _page_count: int) -> list[dict]:
        with render_page(pdf.read_bytes(), 1) as page:
            # All printed text on the one selected fixture is in this region.
            with page.crop((0, 0, page.width, round(page.height * .65))) as crop:
                crop.thumbnail((1280, 1280))
                messages = [{"role": "user", "content": [
                    {"type": "image", "image": crop}, {"type": "text", "text": "OCR:"},
                ]}]
                inputs = processor.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                                                       return_dict=True, return_tensors="pt")
        with torch.inference_mode():
            generated = model.generate(**inputs, max_new_tokens=VL_MAX_TOKENS, max_time=VL_MAX_SECONDS,
                                       do_sample=False)
        text = processor.batch_decode(generated[:, inputs["input_ids"].shape[-1]:],
                                      skip_special_tokens=True, clean_up_tokenization_spaces=False)[0]
        return [{"text": text, "status": "SUCCESS" if text.strip() else "FAILED", "tables": []}]

    return run, f"PaddleOCR-VL-1.5 transformers/{version('transformers')} torch/{version('torch')} CPU"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--candidate", choices=("paddle", "docling", "paddle-vl"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    # Offline inference, including Hugging Face layers inside the optional stacks.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    items = json.loads((args.directory / "manifest.json").read_text(encoding="utf-8"))
    records = []
    with MemoryMonitor() as memory:
        starting = perf_counter()
        make_runner = {"paddle": paddle_runner, "docling": docling_runner, "paddle-vl": paddle_vl_runner}[args.candidate]
        run, provider = make_runner(args.models.resolve())
        startup_ms = round((perf_counter() - starting) * 1000, 2)
        files = ("interest-certificate-scanned.pdf",) if args.candidate == "paddle-vl" else FILES
        for item in items:
            if item["file"] not in files:
                continue
            starting = perf_counter()
            record = {"file": item["file"]}
            try:
                actual = run(args.directory / item["file"], len(item["pages"]))
                record["pages"] = score_pages(item["pages"], actual)
            except Exception as error:
                record.update(error=f"{type(error).__name__}: {error}", pages=score_pages(item["pages"], []))
            record["wall_ms"] = round((perf_counter() - starting) * 1000, 2)
            records.append(record)
    report = {"provider": provider, "startup_ms": startup_ms, "memory": memory.stats(), "records": records}
    if args.candidate == "paddle-vl":
        report["generation_limits"] = {"max_new_tokens": VL_MAX_TOKENS, "max_seconds": VL_MAX_SECONDS}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

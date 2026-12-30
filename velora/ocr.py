"""Image-only interface for OCR providers that run on the local machine."""

from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Protocol

from PIL.Image import Image, Transpose


@dataclass(frozen=True)
class OcrLine:
    text: str
    box: tuple[float, float, float, float]
    score: float


class OcrProvider(Protocol):
    version: str

    def read(self, image: Image) -> list[OcrLine]: ...


class RapidOcr:
    """Use only the packaged PP-OCR models and the CPU execution provider."""

    def __init__(self):
        import rapidocr
        from rapidocr import RapidOCR

        model_dir = Path(rapidocr.__file__).resolve().parent / "models"
        model_paths = {
            "Det.model_path": model_dir / "PP-OCRv6_det_small.onnx",
            "Cls.model_path": model_dir / "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
            "Rec.model_path": model_dir / "PP-OCRv6_rec_small.onnx",
        }
        if not all(path.is_file() for path in model_paths.values()):
            raise RuntimeError("RapidOCR bundled models are missing. Reinstall the pinned OCR package.")
        self.version = f"rapidocr/{version('rapidocr')} PP-OCRv6-small onnxruntime/{version('onnxruntime')} CPU"
        self.engine = RapidOCR(params={
            **{key: str(path) for key, path in model_paths.items()},
            "Global.log_level": "error",
            "EngineConfig.onnxruntime.intra_op_num_threads": 2,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            "EngineConfig.onnxruntime.use_cuda": False,
        })

    def read(self, image: Image) -> list[OcrLine]:
        lines = self.infer(image)
        if image.width <= image.height:
            return lines
        horizontal = sum(len(line.text) for line in lines
                         if line.box[2] - line.box[0] >= line.box[3] - line.box[1])
        if horizontal >= 35 and horizontal >= .75 * sum(len(line.text) for line in lines):
            return lines
        candidates = [lines]
        for direction in (Transpose.ROTATE_90, Transpose.ROTATE_270):
            with image.transpose(direction) as rotated:
                detected = self.infer(rotated)
            adjusted = []
            for line in detected:
                x0, y0, x1, y1 = line.box
                if direction == Transpose.ROTATE_90:
                    box = (image.width - y1, x0, image.width - y0, x1)
                else:
                    box = (y0, image.height - x1, y1, image.height - x0)
                adjusted.append(OcrLine(line.text, box, line.score))
            candidates.append(adjusted)
        return max(candidates, key=lambda group: sum(len(line.text) * line.score**2 for line in group))

    def infer(self, image: Image) -> list[OcrLine]:
        result = self.engine(image)
        if result.boxes is None or result.txts is None or result.scores is None:
            return []
        return [
            OcrLine(text.strip(), (float(min(box[:, 0])), float(min(box[:, 1])),
                                   float(max(box[:, 0])), float(max(box[:, 1]))), float(score))
            for text, box, score in zip(result.txts, result.boxes, result.scores, strict=True)
            if text.strip()
        ]

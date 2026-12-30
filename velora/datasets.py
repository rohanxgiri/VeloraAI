"""Download and inspect a bounded sample of revision-pinned synthetic PDFs."""

import argparse
import json
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from urllib.request import Request, urlopen

import pdfplumber

DATASETS = {
    "Indian-Income-Tax-Returns": "5a24f1ef753fa6ae29b28afd7919ebddc5fd4c23",
    "Indian-Bank-Statements": "e921370fcd61cdeeb25a55fa34e476dfabf18be8",
}
HUB = "https://huggingface.co"
MAX_ASSET = 10 * 1024 * 1024


def fetch(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "Velora-M1B-public-synthetic-sampler/1"})
    with urlopen(request, timeout=40) as response:
        data = response.read(MAX_ASSET + 1)
    if len(data) > MAX_ASSET:
        raise ValueError("Public sample asset exceeds the download limit.")
    return data


def field_paths(value, prefix=""):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from field_paths(child, f"{prefix}.{key}" if prefix else key)
    elif isinstance(value, list):
        for child in value:
            yield from field_paths(child, prefix + "[]")
    else:
        yield prefix


def inspect_pdf(data: bytes, annotations: dict) -> dict:
    with pdfplumber.open(BytesIO(data), strict_metadata=True) as pdf:
        pages = []
        headings = []
        numeric_tokens = set()
        for page in pdf.pages:
            text = page.extract_text() or ""
            pages.append({"page": page.page_number, "native_chars": len(text.strip()),
                          "has_images": bool(page.images)})
            headings.extend(re.findall(r"(?i)\bITR\s*[-– ]\s*[1456]\b", "\n".join(text.splitlines()[:18])))
            for token in re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?![\w.])", text):
                numeric_tokens.add(Decimal(token.rstrip(",").replace(",", "")))
            page.close()
    financials = annotations.get("financials", {})
    probes = {key: annotations.get(key) for key in ("opening_balance", "closing_balance")}
    if isinstance(financials, dict):
        probes.update({f"financials.{key}": financials.get(key) for key in ("income", "tax", "cess", "total_payable")})
    presence = {}
    if any(page["native_chars"] for page in pages):
        for key, raw in probes.items():
            if raw is not None:
                try:
                    presence[key] = Decimal(str(raw).replace(",", "")) in numeric_tokens
                except InvalidOperation:
                    presence[key] = None
    return {"pages": pages, "printed_form_markers": sorted(set(headings)), "visible_number_probes": presence}


def sample_dataset(name: str, revision: str, destination: Path) -> dict:
    repo = f"AgamiAI/{name}"
    metadata = json.loads(fetch(f"{HUB}/api/datasets/{repo}/revision/{revision}"))
    license_name = (metadata.get("cardData") or {}).get("license")
    if metadata["sha"] != revision or license_name != "apache-2.0":
        raise ValueError(f"Unexpected dataset revision or license for {repo}.")
    base_url = f"{HUB}/datasets/{repo}/resolve/{revision}"
    card = fetch(f"{base_url}/README.md")
    if b"synthetic" not in card.lower():
        raise ValueError(f"The pinned card does not establish synthetic data for {repo}.")
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "README.source.md").write_bytes(card)

    mapping = defaultdict(set)
    for entry in metadata["siblings"]:
        path = PurePosixPath(entry["rfilename"])
        if len(path.parts) == 3 and path.parts[0] == "train" and path.suffix in {".pdf", ".json"}:
            if any(part in {".", ".."} or "\\" in part or ":" in part for part in path.parts):
                raise ValueError("Unexpected path in the synthetic repository.")
            mapping[path.with_suffix("")].add(path.suffix)
    groups = defaultdict(list)
    unpaired = []
    for path, extensions in sorted(mapping.items()):
        if extensions == {".pdf", ".json"}:
            groups[path.parent.name].append(path)
        else:
            unpaired.append({"path": str(path), "present": sorted(extensions)})
    report = {"repo": repo, "revision": revision, "license": license_name,
              "paired_by_directory": {group: len(paths) for group, paths in groups.items()},
              "unpaired": unpaired, "samples": [], "total_sample_bytes": 0}
    for paths in groups.values():
        # First, quartiles, and last give a stable small sample of each template family.
        for index in sorted({((len(paths) - 1) * i) // 4 for i in range(5)}):
            path = paths[index]
            pdf_path, json_path = path.with_suffix(".pdf"), path.with_suffix(".json")
            sample = {"pdf": str(pdf_path), "json": str(json_path), "assets": {}, "issues": []}
            report["samples"].append(sample)
            assets = {}
            for remote in (pdf_path, json_path):
                local = destination.joinpath(*remote.parts)
                try:
                    data = fetch(f"{base_url}/{quote(str(remote), safe='/')}")
                except (OSError, ValueError) as error:
                    sample["issues"].append(f"{remote.suffix}: {type(error).__name__}")
                    continue
                local.parent.mkdir(parents=True, exist_ok=True)
                local.write_bytes(data)
                assets[remote.suffix] = data
                sample["assets"][remote.suffix] = {"bytes": len(data), "sha256": sha256(data).hexdigest()}
                report["total_sample_bytes"] += len(data)
            inspect_pair(sample, assets)
    compare_variants(report)
    return report


def inspect_pair(sample: dict, assets: dict) -> None:
    labels = {}
    if ".json" in assets:
        try:
            labels = json.loads(assets[".json"])
            if not isinstance(labels, dict):
                raise ValueError("Expected an object annotation.")
            sample["ground_truth_paths"] = sorted(set(field_paths(labels)))
            form = labels.get("form")
            if form in ("ITR-1", "ITR-4", "ITR-5", "ITR-6"):
                sample["annotated_form"] = form
        except (ValueError, UnicodeError):
            sample["issues"].append("Invalid JSON annotation.")
            labels = {}
    if ".pdf" in assets:
        try:
            sample.update(inspect_pdf(assets[".pdf"], labels))
        except Exception as error:
            sample["issues"].append(f"Unreadable PDF: {type(error).__name__}")


def compare_variants(report: dict) -> None:
    candidates = {sample["json"]: sample for sample in report["samples"] if ".json" in sample["assets"]}
    pairs = []
    for name, sample in candidates.items():
        if "_Scanned" not in name:
            continue
        digital_name = name.replace("_Scanned", "_Digital")
        if digital_name in candidates:
            digital = candidates[digital_name]
            pairs.append({"scanned": name, "digital": digital_name,
                          "annotation_bytes_match": sample["assets"][".json"] == digital["assets"][".json"]})
    report["same_id_digital_scan_comparison"] = pairs


def local_probes(dataset: dict, directory: Path, provider) -> list[dict]:
    from .pdf_ingest import extract_pdf
    from .structured import extract_fields

    seen = set()
    probes = []
    for sample in dataset["samples"]:
        if ".pdf" not in sample["assets"]:
            continue
        relative = PurePosixPath(sample["pdf"])
        if relative.parent in seen:
            continue
        seen.add(relative.parent)
        local = directory.joinpath(*relative.parts).resolve()
        if not local.is_relative_to(directory.resolve()) or local.stat().st_size > MAX_ASSET:
            raise ValueError("Invalid cached sample path or size.")
        pdf = local.read_bytes()
        if sha256(pdf).hexdigest() != sample["assets"][".pdf"]["sha256"]:
            raise ValueError("The cached PDF differs from the downloaded sample.")
        result = extract_pdf(pdf, ocr=provider)
        fields = extract_fields(result.document_id, result.kind, result.pages)
        probes.append({
            "pdf": str(relative), "provider": provider.version if provider else result.parser,
            "kind": result.kind, "status": result.status, "issues": result.issues,
            "duration_ms": result.duration_ms, "page_status": [page["status"] for page in result.pages],
            "field_candidates": sorted(key for key, value in fields.items() if value["value"] is not None),
        })
    return probes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--inspect-only", action="store_true", help="Reinspect and verify already downloaded bytes.")
    parser.add_argument("--probe", choices=("native", "rapidocr"), help="Run one local parsing probe per family.")
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    manifest = args.directory / "manifest.json"
    if args.inspect_only:
        report = json.loads(manifest.read_text(encoding="utf-8"))
        for dataset in report:
            name = dataset["repo"].split("/")[-1]
            if DATASETS.get(name) != dataset["revision"]:
                raise ValueError("The saved dataset revision differs from the supported revision.")
            for sample in dataset["samples"]:
                assets = {}
                for ext, metadata in sample["assets"].items():
                    key = "pdf" if ext == ".pdf" else "json"
                    path = (args.directory / name / sample[key]).resolve()
                    if not path.is_relative_to((args.directory / name).resolve()) or path.stat().st_size > MAX_ASSET:
                        raise ValueError("Invalid cached sample path or size.")
                    data = path.read_bytes()
                    if sha256(data).hexdigest() != metadata["sha256"]:
                        raise ValueError("The cached asset differs from the downloaded sample.")
                    assets[ext] = data
                inspect_pair(sample, assets)
            compare_variants(dataset)
    else:
        report = [sample_dataset(name, revision, args.directory / name) for name, revision in DATASETS.items()]
    if args.probe:
        from .ocr import RapidOcr

        provider = RapidOcr() if args.probe == "rapidocr" else None
        for dataset in report:
            dataset["local_probes"] = local_probes(dataset, args.directory / dataset["repo"].split("/")[-1], provider)
    manifest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for dataset in report:
        print(dataset["repo"], dataset["revision"], len(dataset["samples"]), "pairs selected;",
              dataset["total_sample_bytes"], "bytes downloaded")
    print(manifest)


if __name__ == "__main__":
    main()

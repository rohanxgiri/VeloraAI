"""Measure local document parsing against visible, held-out fixture labels."""

import argparse
import json
import platform
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from statistics import median, quantiles
from threading import Event, Thread
from time import perf_counter

import psutil

from .ocr import RapidOcr
from .pdf_ingest import COMPLETE, extract_pdf
from .structured import MONEY, extract_fields, unresolved_fields


def distance(expected: str, actual: str) -> int:
    row = list(range(len(actual) + 1))
    for index, character in enumerate(expected, 1):
        next_row = [index]
        for position, found in enumerate(actual, 1):
            next_row.append(min(next_row[-1] + 1, row[position] + 1, row[position - 1] + (character != found)))
        row = next_row
    return row[-1]


def text_normalized(value: str) -> str:
    return " ".join(value.casefold().split())


def gpu_read() -> int | None:
    command = shutil.which("nvidia-smi")
    if command is None:
        return None
    try:
        response = subprocess.check_output([command, "--id=0", "--query-gpu=memory.used",
                                            "--format=csv,noheader,nounits"], text=True, timeout=3,
                                           stderr=subprocess.DEVNULL,
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return int(response.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


class MemoryMonitor:
    def __init__(self):
        self.stop = Event()
        self.process = psutil.Process()
        self.ram_peak = self.process.memory_info().rss
        self.gpu_baseline = gpu_read()
        self.gpu_peak = self.gpu_baseline

    def __enter__(self):
        self.monitor = Thread(target=self.sample, daemon=True)
        self.monitor.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.monitor.join()

    def sample(self):
        ticks = 0
        while not self.stop.is_set():
            self.ram_peak = max(self.ram_peak, self.process.memory_info().rss)
            if ticks % 24 == 0:
                gpu = gpu_read()
                if gpu is not None:
                    self.gpu_peak = max(gpu, self.gpu_peak or 0)
            ticks += 1
            self.stop.wait(.05)

    def stats(self) -> dict:
        return {
            "process_peak_rss_mib": round(self.ram_peak / 1024**2, 1),
            "device_vram_baseline_mib": self.gpu_baseline,
            "device_vram_peak_mib": self.gpu_peak,
            "gpu_metric": "device-wide nvidia-smi sample, includes other processes",
        }


def score_pages(expected: list[dict], actual: list[dict]) -> list[dict]:
    scores = []
    for index, page in enumerate(expected):
        result = actual[index] if index < len(actual) else {}
        page_score = {"expected_ocr": page["image_only"], "processed": result.get("status") == "SUCCESS",
                      "duration_ms": result.get("duration_ms"), "issue": result.get("issue")}
        if page["image_only"]:
            truth = text_normalized(page["text"])
            found = text_normalized(result.get("text") or "")
            page_score.update(ocr_reference_chars=len(truth), ocr_char_errors=distance(truth, found))
        table_counts = Counter()
        detected = [table["rows"] for table in result.get("tables", [])]
        for table_index, table in enumerate(page["tables"]):
            output = detected[table_index] if table_index < len(detected) else []
            for row_index, row in enumerate(table):
                actual_row = output[row_index] if row_index < len(output) else []
                for col_index, cell in enumerate(row):
                    table_counts["expected"] += 1
                    if col_index < len(actual_row) and (actual_row[col_index] or "") == cell:
                        table_counts["exact"] += 1
        page_score.update(table_cells_exact=table_counts["exact"], table_cells_expected=table_counts["expected"])
        scores.append(page_score)
    return scores


def run_document(folder: Path, entry: dict, provider) -> dict:
    result = extract_pdf((folder / entry["file"]).read_bytes(), ocr=provider)
    evidence = extract_fields(result.document_id, result.kind, result.pages)
    values = {field: entry["value"] for field, entry in evidence.items()}
    fields = {}
    for field, expected in entry["fields"].items():
        got = values.get(field)
        fields[field] = "missing" if got is None else "exact" if got == expected else "incorrect"
    exceptions = result.status not in COMPLETE or bool(result.issues or unresolved_fields(evidence))
    return {
        "file": entry["file"], "variant": entry["variant"], "expected_kind": entry["kind"], "kind": result.kind,
        "classification_correct": result.kind == entry["kind"], "processing_status": result.status,
        "issues": result.issues, "fields": fields, "pages": score_pages(entry["pages"], result.pages),
        "duration_ms": result.duration_ms, "exception_review": exceptions,
    }


def summarize(results: list[dict]) -> dict:
    fields = Counter(value for result in results for value in result["fields"].values())
    numbers = Counter(value for result in results for key, value in result["fields"].items() if key in MONEY)
    pages = [page for result in results for page in result["pages"]]
    timings = [page["duration_ms"] for page in pages if page["duration_ms"] is not None]
    return {
        "documents": len(results), "classification_exact": sum(row["classification_correct"] for row in results),
        "expected_fields": sum(fields.values()), "exact_fields": fields["exact"], "missing_fields": fields["missing"],
        "incorrect_fields": fields["incorrect"], "critical_numeric_fields": sum(numbers.values()),
        "critical_numeric_errors": numbers["incorrect"], "critical_numeric_missing": numbers["missing"],
        "pages": len(pages), "pages_processed": sum(page["processed"] for page in pages),
        "ocr_reference_chars": sum(page.get("ocr_reference_chars", 0) for page in pages),
        "ocr_char_errors": sum(page.get("ocr_char_errors", 0) for page in pages),
        "table_cells_expected": sum(page["table_cells_expected"] for page in pages),
        "table_cells_exact": sum(page["table_cells_exact"] for page in pages),
        "median_ms_per_page": round(median(timings), 2) if timings else None,
        "p95_ms_per_page": round(quantiles(timings, n=20, method="inclusive")[-1], 2) if len(timings) > 1 else None,
        "manual_approval_documents": len(results),
        "exception_review_documents": sum(row["exception_review"] for row in results),
        "failure_modes": dict(Counter(issue for row in results for issue in row["issues"])),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--provider", choices=("native", "rapidocr"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads((args.directory / "manifest.json").read_text(encoding="utf-8"))
    with MemoryMonitor() as memory:
        then = perf_counter()
        provider = RapidOcr() if args.provider == "rapidocr" else None
        startup = perf_counter() - then
        results = [run_document(args.directory, entry, provider) for entry in manifest]
    report = {
        "platform": platform.platform(), "python": platform.python_version(), "fixture_directory": args.directory.name,
        "provider": provider.version if provider else "pdfplumber native", "startup_ms": round(startup * 1000, 2),
        "memory": memory.stats(), "summary": summarize(results),
        "variants": {variant: summarize([row for row in results if row["variant"] == variant])
                     for variant in sorted({row["variant"] for row in results})},
        "records": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()

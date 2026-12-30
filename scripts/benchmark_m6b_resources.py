"""Measure in-process PDF ingestion cost at the configured limits, using synthetic PDFs only.

Usage: python -I scripts/benchmark_m6b_resources.py OUTPUT.json
Builds PDFs in memory with ReportLab. Nothing is written except the report.
"""

import json
import os
import platform
import sys
import time
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psutil  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402

from velora.pdf_ingest import MAX_BYTES, MAX_PAGES, extract_pdf  # noqa: E402

LINE = "Synthetic interest certificate line 0000 amount INR 12,345.67 TDS INR 1,234.00 reference ZZ-0000. "


def text_pdf(pages: int, lines_per_page: int) -> bytes:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, pageCompression=0)
    for page in range(pages):
        y = 820
        pdf.setFont("Helvetica", 5)
        for line in range(lines_per_page):
            pdf.drawString(10, y, LINE.replace("0000", f"{page:02d}{line:02d}"))
            y -= 6
            if y < 10:
                break
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def measure(label: str, data: bytes) -> dict:
    process = psutil.Process()
    before = process.memory_info().rss
    started = time.perf_counter()
    result = extract_pdf(data, case_year="2026-27", client_id="client-synthetic", document_id="doc-benchmark")
    elapsed = time.perf_counter() - started
    info = process.memory_info()
    peak = getattr(info, "peak_wset", None)
    return {"case": label, "bytes": len(data), "pages": len(result.pages), "status": result.status,
            "seconds": round(elapsed, 2), "rss_growth_mib": round((info.rss - before) / 2**20, 1),
            "process_peak_working_set_mib": round(peak / 2**20, 1) if peak else None}


def main(output: str) -> None:
    cases = [
        ("1 page, ordinary certificate", text_pdf(1, 40)),
        ("10 pages, dense text", text_pdf(10, 135)),
        (f"{MAX_PAGES} pages, dense text (page limit)", text_pdf(MAX_PAGES, 135)),
        (f"{MAX_PAGES + 1} pages (over the page limit)", text_pdf(MAX_PAGES + 1, 5)),
        (f"{MAX_PAGES} pages, light text", text_pdf(MAX_PAGES, 10)),
    ]
    rows = [measure(label, data) for label, data in cases]
    report = {"purpose": "M6B resource measurement of synchronous PDF ingestion", "limits": {
                  "max_bytes": MAX_BYTES, "max_pages": MAX_PAGES, "files_per_batch": 10},
              "machine": {"python": platform.python_version(), "processor": platform.processor(),
                          "cpu_count": os.cpu_count(), "system": platform.system()},
              "results": rows,
              "note": "Times are single-threaded wall-clock on the development host and vary between machines."}
    Path(output).write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    for row in rows:
        print(row)


if __name__ == "__main__":
    main(sys.argv[1])

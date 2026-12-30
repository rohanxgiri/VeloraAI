"""Generate labelled fictional development and held-out document families."""

import argparse
import json
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from .pdf_ingest import render_page

PAGE_SIZE = (595, 842)
WATERMARK = "SYNTHETIC EVALUATION FIXTURE"
TITLES = {
    "FORM_16": "Form 16",
    "FORM_16A": "Form 16A",
    "FORM_26AS": "Form 26AS",
    "AIS": "Annual Information Statement",
    "INTEREST_CERTIFICATE": "Bank Interest Certificate",
    "BANK_STATEMENT": "Bank Statement",
    "TURNOVER_SUMMARY": "Professional Turnover Summary",
    "PRIOR_ITR": "Form ITR-4",
    "UNKNOWN": "Fictional administrative notes",
}
TABLE = [
    ["Date", "Narration", "Debit", "Credit"],
    ["08-06-2025", "Synthetic transfer", "125.50", ""],
    ["19-07-2025", "Synthetic payment", "", "430.00"],
]


def samples(evaluation: bool) -> dict[str, list[tuple[str, str, str]]]:
    def amount(name: str, label: str, dev: int, held: int):
        return name, label, f"{held if evaluation else dev}.00"

    def tds(dev: int, held: int):
        return amount("tds", "Total TDS" if evaluation else "Tax Deducted at Source", dev, held)

    return {
        "FORM_16": [("employer_name", "Employer Name", "Fictional Cedar Lab" if evaluation else "Fictional Linden Lab"),
                    ("tan", "TAN", "ZZZT40318Z" if evaluation else "ZZZT17428Z"),
                    amount("gross_salary", "Gross Salary", 753300, 914600),
                    amount("standard_deduction", "Standard Deduction", 75000, 75000),
                    amount("taxable_salary", "Taxable Salary", 678300, 839600),
                    amount("other_deductions", "Total Chapter VI-A Deductions", 4200, 9300), tds(23100, 31800)],
        "FORM_16A": [("deductor_name", "Deductor Name", "Fictional Amber Bank"),
                     amount("amount_paid", "Amount Paid or Credited", 16700, 24700), tds(1670, 2470)],
        "FORM_26AS": [("deductor_name", "Deductor Name", "Fictional Aurora Services"),
                      amount("tax_credits", "Total Tax Credits", 12600, 21500), tds(11600, 20800)],
        "AIS": [amount("gross_salary", "Gross Salary", 685000, 728000),
                amount("interest_income", "Interest Income", 4180, 7540), tds(8950, 11120)],
        "INTEREST_CERTIFICATE": [("bank_name", "Bank Name", "Fictional Vela Bank"),
                                 amount("interest_income", "Gross Interest", 4870, 6937), tds(487, 693)],
        "BANK_STATEMENT": [("bank_name", "Bank Name", "Fictional Juniper Bank"),
                           ("account_reference", "Account Reference", "DEMO-8192" if evaluation else "DEMO-4711"),
                           ("opening_balance", "Opening Balance", "15020.50" if evaluation else "9950.00"),
                           ("closing_balance", "Closing Balance", "15325.00" if evaluation else "10254.50")],
        "TURNOVER_SUMMARY": [amount("turnover", "Gross Turnover", 342000, 641200),
                             amount("professional_receipts", "Gross Professional Receipts", 50900, 86370)],
        "PRIOR_ITR": [amount("total_income", "Total Income", 629500, 784900),
                      amount("tax_credits", "Total Tax Credits", 21100, 38700)],
        "UNKNOWN": [],
    }


def draw_page(pdf: Canvas, title: str, lines: list[str], table: list[list[str]] | None) -> None:
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(53, 799, WATERMARK)
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(53, 764, title)
    pdf.setFont("Helvetica", 13)
    for index, line in enumerate(lines):
        pdf.drawString(53, 725 - index * 31, line)
    if table:
        x, y, row_height = 53, 400, 27
        columns = [x, x + 109, x + 276, x + 369, x + 472]
        for index, row in enumerate(table):
            for col, value in enumerate(row):
                pdf.drawString(columns[col] + 6, y - index * row_height - 18, value)
            pdf.line(columns[0], y - index * row_height, columns[-1], y - index * row_height)
        end = y - len(table) * row_height
        pdf.line(columns[0], end, columns[-1], end)
        for column in columns:
            pdf.line(column, y, column, end)
    pdf.showPage()


def fixture(kind: str, variant: str, *, evaluation: bool = False) -> tuple[bytes, dict]:
    values = samples(evaluation)[kind]
    if kind != "UNKNOWN":
        values = [
            ("assessment_year", "Assessment Year", "2026-27"),
            ("financial_year", "Financial Year", "2025-26"),
            ("pan", "PAN", "ZZZPZ7053Z" if evaluation else "ZZZPZ1428Z"),
        ] + values
    text = [f"{label}: {value}" for _, label, value in values]
    page_lines = [text[:3], text[3:]] if variant == "mixed" else [text]
    expected_pages = []
    buffer = BytesIO()
    pdf = Canvas(buffer, pagesize=PAGE_SIZE, invariant=1)
    pdf.setTitle("Fictional Velora document intelligence fixture")
    for index, lines in enumerate(page_lines):
        table = TABLE if kind == "BANK_STATEMENT" and index == len(page_lines) - 1 else None
        expected = [WATERMARK, TITLES[kind], *lines]
        if table:
            expected.extend(" ".join(cell for cell in row if cell) for row in table)
        scan = variant in {"scanned", "rotated", "low-quality"} or (variant == "mixed" and index == 1)
        expected_pages.append({"image_only": scan, "text": "\n".join(expected), "tables": [table] if table else []})
        if not scan:
            draw_page(pdf, TITLES[kind], lines, table)
            continue
        native = BytesIO()
        original = Canvas(native, pagesize=PAGE_SIZE, invariant=1)
        draw_page(original, TITLES[kind], lines, table)
        original.save()
        with render_page(native.getvalue(), 1) as image:
            if variant == "low-quality":
                image.thumbnail((560, 790), Image.Resampling.BILINEAR)
                image = ImageEnhance.Contrast(image.filter(ImageFilter.GaussianBlur(.65))).enhance(.52)
                compressed = BytesIO()
                image.save(compressed, format="JPEG", quality=32)
                compressed.seek(0)
                image = Image.open(compressed)
            if variant == "rotated":
                image = image.transpose(Image.Transpose.ROTATE_90)
            width, height = image.size
            page_size = PAGE_SIZE[::-1] if width > height else PAGE_SIZE
            pdf.setPageSize(page_size)
            pdf.drawImage(ImageReader(image), 0, 0, width=page_size[0], height=page_size[1])
            pdf.showPage()
            pdf.setPageSize(PAGE_SIZE)
    pdf.save()
    return buffer.getvalue(), {
        "kind": kind, "variant": variant, "fields": {key: value for key, _, value in values}, "pages": expected_pages,
    }


def generate(directory: Path, split: str) -> list[dict]:
    evaluation = split == "evaluation"
    directory.mkdir(parents=True, exist_ok=True)
    manifest = []
    variants = ("digital", "scanned", "mixed", "rotated", "low-quality") if evaluation else ("digital", "scanned")
    for kind in TITLES:
        for variant in variants:
            if kind in {"PRIOR_ITR", "UNKNOWN"} and variant != "digital":
                continue
            data, entry = fixture(kind, variant, evaluation=evaluation)
            name = f"{kind.lower().replace('_', '-')}-{variant}.pdf"
            (directory / name).write_bytes(data)
            manifest.append({"file": name, **entry})
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--split", choices=("development", "evaluation"), required=True)
    args = parser.parse_args()
    print(f"Generated {len(generate(args.directory, args.split))} {args.split} documents.")


if __name__ == "__main__":
    main()

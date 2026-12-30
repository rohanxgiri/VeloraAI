"""Generate purely synthetic PDFs and run the native-text intake + review workflow."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from reportlab.pdfgen.canvas import Canvas
from velora.core import Profile, analyze
from velora.pdf_ingest import ingest_pdf
from velora.tax_preview import preview_new_regime_tax

def make_pdf(path: Path, lines: list[str]) -> None:
    c = Canvas(str(path), invariant=1)
    c.setTitle("Synthetic Velora AI test document")
    for i, line in enumerate(lines):
        c.drawString(48, 790 - 20*i, line)
    c.showPage()
    c.save()

def main():
    with TemporaryDirectory() as td:
        p=Path(td)
        make_pdf(p/"salary.pdf", ["Form 16", "SYNTHETIC TEST ONLY", "Assessment Year: 2026-27", "Gross salary: INR 850000"])
        make_pdf(p/"other.pdf", ["Unrecognised report", "SYNTHETIC TEST ONLY"])
        docs = [ingest_pdf(f) for f in sorted(p.glob("*.pdf"))]
        profile=Profile("DEMO-001", "ITR-1", salary=True, interest=True, tax_credits=True, business=False)
        out=analyze(profile, docs)
        # Standalone calculation demonstration with explicit pre-computed taxable income;
        # intentionally NOT derived from these documents or attached as verified case result.
        out["separate_tax_preview_demo"]=preview_new_regime_tax(1210000, resident_individual=True, ordinary_income_only=True)
        print(json.dumps(out, indent=2))

if __name__ == "__main__":
    main()

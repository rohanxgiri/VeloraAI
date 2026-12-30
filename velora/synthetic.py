"""Generate publicly reusable, fictional PDF fixtures for M1A."""

import argparse
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


def make_pdf(*pages: list[str], scan: bool = False, password: str | None = None) -> bytes:
    buffer = BytesIO()
    encrypt = StandardEncryption(password, strength=128) if password else None
    pdf = Canvas(buffer, pagesize=(595, 842), invariant=1, encrypt=encrypt)
    pdf.setTitle("Velora AI synthetic test document")
    for lines in pages:
        if scan:
            image = Image.new("RGB", (595, 842), "white")
            ImageDraw.Draw(image).multiline_text((45, 50), "\n".join(["SYNTHETIC TEST ONLY", *lines]), fill="black")
            pdf.drawImage(ImageReader(image), 0, 0, width=595, height=842)
        else:
            for index, line in enumerate(["SYNTHETIC TEST ONLY", *lines]):
                pdf.drawString(45, 790 - index * 20, line)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def fixtures() -> dict[str, bytes]:
    year = "Assessment Year: 2026-27"
    client = "Client Reference: client-demo"
    salary = make_pdf(["Form 16", year, client])
    return {
        "form16.pdf": salary,
        "form26as.pdf": make_pdf(["Form 26AS", year, client]),
        "ais.pdf": make_pdf(["Annual Information Statement", year, client]),
        "duplicate.pdf": salary,
        "unknown.pdf": make_pdf(["Unlabelled synthetic statement", year, client]),
        "wrong-year.pdf": make_pdf(["Form 16", "Financial Year: 2024-25", client]),
        "mixed.pdf": make_pdf(["Form 16", year, client], ["Form 16A", year, client]),
        "scanned.pdf": make_pdf(["Interest Certificate", year, client], scan=True),
        "corrupt.pdf": b"%PDF-1.7\nsynthetic damaged document\n%%EOF\n",
        "protected.pdf": make_pdf(["Interest Certificate", year, client], password="synthetic-fixture-only"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    directory.mkdir(parents=True, exist_ok=True)
    for name, content in fixtures().items():
        path = directory / name
        with path.open("xb") as file:
            file.write(content)
        print(path)


if __name__ == "__main__":
    main()

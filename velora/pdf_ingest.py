"""Page-first document parsing and classification shared by the CLI and API."""

import re
from contextlib import closing
from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import perf_counter
from typing import Protocol

import pdfplumber
import pypdfium2
from pdfminer.pdfdocument import PDFEncryptionError
from pdfplumber.utils.exceptions import PdfminerException

from .core import PATTERNS, Document, classify_text
from .ocr import OcrProvider

MAX_BYTES = 15 * 1024 * 1024
MAX_PAGES = 100
MAX_TEXT_PER_PAGE = 100_000
MAX_OCR_PAGES = 20
MAX_RENDER_SIDE = 2100
PARSER = f"pdfplumber/{pdfplumber.__version__}"
PDF_HEADER = re.compile(rb"^%PDF-[12]\.\d(?:\r|\n)")
PERIOD = re.compile(
    r"\b(assessment[ \t]+year|a\.?y\.?|financial[ \t]+year|f\.?y\.?)"
    r"[ \t]*[:\-]?[ \t]*(20\d{2})[ \t]*[-–/][ \t]*(20\d{2}|\d{2})\b",
    re.IGNORECASE,
)
CLIENT_REFERENCE = re.compile(r"(?im)^client reference[ \t]*:[ \t]*([a-zA-Z0-9_-]+)[ \t]*$")
ACCOUNT_TITLE = re.compile(
    r"(?im)^[ \t]*(?:(?:current[ \t]*&[ \t]*savings?|savings?|current)[ \t]+)?account[ \t]*statement\b"
)
BANK_REFERENCE = re.compile(r"(?i)\b(?:IFSC|MICR)\s*Code\b")
LEDGER_HEADER = re.compile(r"(?im)^(?=[^\n]*\bDate\b)(?=[^\n]*\bBalance\b)"
                           r"(?=[^\n]*(?:Debit|Credit|\b[DC]r\s*Amount\b))[^\n]+$")
OCR_HEADER = re.compile(r"(?i)(?:(?:txn|value|transaction|txn posted)\s*date|date|debit|credit|amount|dr amount|cr amount|balance)")
KINDS = frozenset(kind for kind, _ in PATTERNS)
OCR_ISSUES = frozenset({"NO_NATIVE_TEXT", "LARGE_IMAGE", "PAGE_EXTRACTION_FAILED"})
COMPLETE = frozenset({"NATIVE_EXTRACTED", "OCR_EXTRACTED"})

REASONS = {
    "EMPTY_FILE": "The upload contains no data.",
    "INVALID_PDF": "The upload has an invalid PDF header.",
    "CORRUPT_PDF": "The PDF could not be opened or has an invalid structure.",
    "ENCRYPTED_PDF": "The PDF is encrypted or password protected. Request an accessible copy.",
    "PAGE_LIMIT": "The PDF exceeds the page limit.",
    "PAGE_EXTRACTION_FAILED": "Native extraction failed on one or more pages.",
    "TEXT_LIMIT": "A PDF page exceeds the native text limit.",
    "NO_NATIVE_TEXT": "One or more pages have no usable native text. OCR is required.",
    "LARGE_IMAGE": "A page contains a large image region that requires OCR review.",
    "MIXED_CLASSIFICATION": "Multiple document types were detected. Request separate PDFs.",
    "MIXED_PERIOD": "Conflicting or invalid periods were detected. Request a single-period PDF.",
    "WRONG_PERIOD": "The detected period differs from the case assessment year.",
    "CLIENT_MISMATCH": "A document client reference conflicts with the case client.",
    "UNKNOWN_CLASSIFICATION": "The CA must identify the document type.",
    "UNCONFIRMED_PERIOD": "The CA must verify the document period.",
    "VERIFY_DOCUMENT": "The CA must verify the document type, client, period, and evidence.",
    "OCR_EMPTY": "The local OCR provider found no usable text on a page.",
    "OCR_FAILED": "Local OCR could not process a page.",
    "OCR_PAGE_LIMIT": "The document exceeds the local OCR page budget.",
    "OCR_INTERRUPTED": "Local OCR reached the processing attempt limit after interruption.",
    "FIELD_REVIEW_REQUIRED": "An extracted field is ambiguous or needs verification.",
}


@dataclass
class PdfOutcome:
    status: str = "FAILED"
    ocr_status: str = "NOT_ASSESSED"
    kind: str = "UNKNOWN"
    assessment_year: str | None = None
    issues: list[str] = field(default_factory=list)
    pages: list[dict] = field(default_factory=list)
    signals: list[dict] = field(default_factory=list)
    parser: str = PARSER
    document_id: str | None = None
    duration_ms: float = 0


class DocumentParser(Protocol):
    def __call__(self, data: bytes, *, case_year: str | None = None, client_id: str | None = None,
                 document_id: str | None = None, ocr: OcrProvider | None = None) -> PdfOutcome: ...


def pdf_header(data: bytes) -> bool:
    return PDF_HEADER.match(data) is not None


def assessment_year(start: int) -> str:
    return f"{start:04d}-{(start + 1) % 100:02d}"


def signal_region(page: dict, match: re.Match) -> dict:
    return next((region for region in page["regions"] if region["start"] <= match.end() - 1 < region["end"]), {})


def has_ocr_ledger_header(page: dict, text: str) -> bool:
    """Check separately detected bank ledger headings on a single visual row."""
    boxes = []
    for region in page["regions"]:
        if region.get("method") != "OCR" or region.get("score", 0) < .75:
            continue
        label = " ".join(text[region["start"]:region["end"]].casefold().split())
        if not OCR_HEADER.fullmatch(label):
            continue
        x0, y0, x1, y1 = region["box"]
        boxes.append((label, x0, (y0 + y1) / 2, max(1, y1 - y0)))
    for label, x, center, height in boxes:
        if label != "balance":
            continue
        left = [(candidate, x0) for candidate, x0, middle, _ in boxes
                if x0 < x and abs(center - middle) <= height * .6]
        if any(date_x < amount_x for date, date_x in left if date.endswith("date")
               for amount, amount_x in left if amount in {"debit", "credit", "amount", "dr amount", "cr amount"}):
            return True
    return False


def add_signal(outcome: PdfOutcome, field_name: str, value: str | None, page: dict, match: re.Match) -> None:
    start, end = match.span()
    region = signal_region(page, match)
    outcome.signals.append({
        "field": field_name, "value": value, "page": page["page"],
        "start": start, "end": end, "quote": match.group(),
        "method": region.get("method", page.get("method")), "box": region.get("box"), "space": region.get("space"),
    })


def extract_pdf(data: bytes, *, case_year: str | None = None, client_id: str | None = None,
                document_id: str | None = None, ocr: OcrProvider | None = None) -> PdfOutcome:
    started = perf_counter()
    outcome = read_pages(data, ocr)
    outcome.document_id = document_id or sha256(data).hexdigest()
    outcome.duration_ms = round((perf_counter() - started) * 1000, 2)
    for page in outcome.pages:
        page["document_id"] = outcome.document_id
    if outcome.pages:
        classify_pages(outcome, case_year, client_id)
    return outcome


def read_pages(data: bytes, ocr: OcrProvider | None) -> PdfOutcome:
    if not data:
        return PdfOutcome(issues=["EMPTY_FILE"])
    if not pdf_header(data):
        return PdfOutcome(issues=["INVALID_PDF"])
    if b"%%EOF" not in data[-4096:]:
        return PdfOutcome(issues=["CORRUPT_PDF"])

    outcome = PdfOutcome()
    ocr_attempts = 0
    try:
        with pdfplumber.open(BytesIO(data), strict_metadata=True) as pdf:
            if pdf.doc.encryption is not None:
                return PdfOutcome(issues=["ENCRYPTED_PDF"])
            if not pdf.pages:
                return PdfOutcome(issues=["CORRUPT_PDF"])
            if len(pdf.pages) > MAX_PAGES:
                return PdfOutcome(issues=["PAGE_LIMIT"])
            for page in pdf.pages:
                started = perf_counter()
                result = extract_page(page)
                if ocr and result["issue"] in OCR_ISSUES:
                    ocr_attempts += 1
                    if ocr_attempts <= MAX_OCR_PAGES:
                        recognize_page(data, result, ocr)
                    else:
                        result["issue"] = "OCR_PAGE_LIMIT"
                result["duration_ms"] = round((perf_counter() - started) * 1000, 2)
                outcome.pages.append(result)
                page.close()
    except PDFEncryptionError:
        return PdfOutcome(issues=["ENCRYPTED_PDF"])
    except PdfminerException as error:
        encrypted = error.args and isinstance(error.args[0], PDFEncryptionError)
        return PdfOutcome(issues=["ENCRYPTED_PDF" if encrypted else "CORRUPT_PDF"])
    except Exception:
        # Parser messages can contain document data.
        return PdfOutcome(issues=["CORRUPT_PDF"])

    outcome.issues = list(dict.fromkeys(page["issue"] for page in outcome.pages if page["issue"]))
    needs_ocr = bool(OCR_ISSUES.intersection(outcome.issues))
    if ocr_attempts:
        if outcome.issues:
            any_success = any(page["status"] == "SUCCESS" for page in outcome.pages)
            outcome.status = "PARTIAL_SUCCESS" if any_success else "FAILED"
            outcome.ocr_status = "PARTIAL_SUCCESS" if any_success else "FAILED"
        else:
            outcome.status, outcome.ocr_status = "OCR_EXTRACTED", "COMPLETED"
    elif needs_ocr:
        outcome.status, outcome.ocr_status = "OCR_REQUIRED", "REQUIRED_ADAPTER_UNAVAILABLE"
    elif outcome.issues:
        outcome.status, outcome.ocr_status = "FAILED", "NOT_ASSESSED"
    else:
        outcome.status, outcome.ocr_status = "NATIVE_EXTRACTED", "NOT_REQUIRED"
    return outcome


def extract_page(page: pdfplumber.page.Page) -> dict:
    result = {
        "page": page.page_number, "text": None, "issue": None, "status": "SUCCESS",
        "width": page.width, "height": page.height,
        "method": "NATIVE", "parser": PARSER, "model": None, "regions": [], "tables": [], "warnings": [],
    }
    try:
        text = page.extract_text() or ""
        if len(text) > MAX_TEXT_PER_PAGE:
            return result | {"issue": "TEXT_LIMIT", "status": "FAILED"}
        result["text"] = text
        if not any(character.isalnum() for character in text):
            return result | {"issue": "NO_NATIVE_TEXT", "status": "OCR_REQUIRED"}
        if any(image["width"] * image["height"] >= page.width * page.height / 2 for image in page.images):
            result.update(issue="LARGE_IMAGE", status="OCR_REQUIRED")
    except Exception:
        return result | {"issue": "PAGE_EXTRACTION_FAILED", "status": "FAILED"}

    offset = 0
    try:
        for line in page.extract_text_lines(return_chars=False)[:2000]:
            index = text.find(line["text"], offset)
            if index >= 0:
                offset = index + len(line["text"])
                result["regions"].append({"start": index, "end": offset, "method": "NATIVE",
                                          "box": [line[key] for key in ("x0", "top", "x1", "bottom")],
                                          "space": "PDF_POINTS_TOP_LEFT"})
        if page.lines or page.rects:
            for table in page.find_tables()[:20]:
                if len(table.cells) <= 2000:
                    result["tables"].append({"box": list(table.bbox), "space": "PDF_POINTS_TOP_LEFT",
                                             "rows": table.extract()})
                else:
                    result["warnings"].append("TABLE_CELL_LIMIT")
    except Exception:
        result["warnings"].append("LAYOUT_EXTRACTION_FAILED")
    return result


def render_page(data: bytes, page_number: int):
    with pypdfium2.PdfDocument(data) as pdf:
        with closing(pdf[page_number - 1]) as page:
            width, height = page.get_size()
            scale = min(2.5, MAX_RENDER_SIDE / max(width, height))
            with closing(page.render(scale=scale)) as bitmap:
                return bitmap.to_pil().convert("RGB")


def recognize_page(data: bytes, page: dict, ocr: OcrProvider) -> None:
    page["model"] = ocr.version
    old_issue = page["issue"]
    page["warnings"].append(old_issue)
    try:
        with render_page(data, page["page"]) as image:
            lines = ocr.read(image)
        if not any(any(char.isalnum() for char in line.text) for line in lines):
            page.update(issue="OCR_EMPTY", status="FAILED")
            return
        native = (page["text"] or "").strip("\n") if old_issue == "LARGE_IMAGE" else ""
        if not native:
            page["regions"] = []
        text = native
        existing = {line.strip().casefold() for line in native.splitlines()}
        for line in lines:
            if line.text.casefold() in existing:
                continue
            start = len(text) + bool(text)
            text += ("\n" if text else "") + line.text
            page["regions"].append({"start": start, "end": len(text), "method": "OCR", "box": list(line.box),
                                    "space": "RENDERED_PIXELS_TOP_LEFT", "score": line.score})
        if len(text) > MAX_TEXT_PER_PAGE:
            page.update(issue="TEXT_LIMIT", status="FAILED", regions=[])
        else:
            page.update(text=text, issue=None, status="SUCCESS", method="NATIVE_AND_OCR" if native else "OCR")
    except Exception:
        page.update(issue="OCR_FAILED", status="FAILED")


def classify_pages(outcome: PdfOutcome, case_year: str | None, client_id: str | None) -> None:
    kinds: set[str] = set()
    years: set[str | None] = set()
    mismatched_client = False
    for page in outcome.pages:
        text = page["text"] or ""
        for kind, pattern in PATTERNS:
            for match in re.finditer(pattern, text):
                # An OCR heading detected at a low engine score is a review signal only.
                region = signal_region(page, match)
                if region.get("score", 1) < 0.75:
                    page["warnings"].append("OCR_HEADING_UNCERTAIN")
                    continue
                kinds.add(kind)
                add_signal(outcome, "kind", kind, page, match)
        account = ACCOUNT_TITLE.search(text)
        if account and BANK_REFERENCE.search(text) and (LEDGER_HEADER.search(text) or has_ocr_ledger_header(page, text)):
            region = signal_region(page, account)
            near_top = text.count("\n", 0, account.start()) < 40
            if region.get("space") == "PDF_POINTS_TOP_LEFT":
                near_top = region["box"][1] < .65 * page["height"]
            if near_top and region.get("score", 1) >= .75:
                kinds.add("BANK_STATEMENT")
                add_signal(outcome, "kind", "BANK_STATEMENT", page, account)
        for match in PERIOD.finditer(text):
            label, first, last = match.groups()
            start = int(first)
            valid = last in {str(start + 1), f"{(start + 1) % 100:02d}"}
            year = assessment_year(start + int(label.lower().startswith("f"))) if valid else None
            years.add(year)
            add_signal(outcome, "assessment_year", year, page, match)
        for match in CLIENT_REFERENCE.finditer(text):
            mismatched_client |= client_id is not None and match[1] != client_id
            add_signal(outcome, "client_reference", None, page, match)

    if len(kinds) == 1:
        outcome.kind = next(iter(kinds))
    elif kinds:
        outcome.issues.append("MIXED_CLASSIFICATION")
    else:
        outcome.issues.append("UNKNOWN_CLASSIFICATION")
    if len(years) > 1 or None in years:
        outcome.issues.append("MIXED_PERIOD")
    elif years:
        outcome.assessment_year = next(iter(years))
        if case_year and case_year != outcome.assessment_year:
            outcome.issues.append("WRONG_PERIOD")
    else:
        outcome.issues.append("UNCONFIRMED_PERIOD")
    if mismatched_client:
        outcome.issues.append("CLIENT_MISMATCH")


def ingest_pdf(path: Path) -> Document:
    if path.suffix.lower() != ".pdf":
        raise ValueError("Only PDFs are supported.")
    with path.open("rb") as file:
        data = file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return Document("oversize-" + sha256(str(path).encode()).hexdigest()[:16], "UNKNOWN", "FAILED", None, "File exceeds demo size limit.")
    doc_id = sha256(data).hexdigest()
    result = extract_pdf(data)
    if result.status != "NATIVE_EXTRACTED":
        return Document(doc_id, "UNKNOWN", "FAILED", None, REASONS[result.issues[0]])
    return classify_text(doc_id, "\n".join(page["text"] or "" for page in result.pages))

"""Durable local OCR work over the existing case and document records."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .db import CaseRow, DocumentRow, iso_time, new_id, utc_now
from .ocr import OcrProvider
from .pdf_ingest import COMPLETE, MAX_BYTES, OCR_ISSUES, DocumentParser, PdfOutcome, extract_pdf
from .structured import extract_fields
from .workflow import ReviewConflict, audit, evaluate

LOGGER = logging.getLogger(__name__)
MAX_ATTEMPTS = 2
LEASE = timedelta(minutes=10)


def case_write_statement(session: Session, statement):
    if session.get_bind().dialect.name == "sqlite":
        session.execute(text("BEGIN IMMEDIATE"))
        return statement
    return statement.with_for_update()


def processing_summary(result: PdfOutcome) -> dict:
    return {
        "status": result.status, "ocr_status": result.ocr_status, "kind": result.kind,
        "assessment_year": result.assessment_year, "issues": result.issues,
        "parser": result.parser, "page_count": len(result.pages), "duration_ms": result.duration_ms,
        "problem_pages": [page["page"] for page in result.pages if page["issue"]],
        "fields": extract_fields(result.document_id, result.kind, result.pages),
    }


def enqueue(document: DocumentRow) -> None:
    previous = document.processing.get("job", {})
    document.processing = document.processing | {
        "ocr_status": "QUEUED",
        "job": {"state": "QUEUED", "attempts": previous.get("attempts", 0)},
    }
    document.status = "PROCESSING"


def retry_document(document: DocumentRow, revision: int) -> None:
    if revision != document.revision:
        raise ReviewConflict("The document changed. Refresh its revision before retrying.")
    metadata = document.processing
    retryable = metadata["ocr_status"] in {"FAILED", "PARTIAL_SUCCESS", "REQUIRED_ADAPTER_UNAVAILABLE"}
    if document.status != "FAILED" or not document.stored or not retryable:
        raise ReviewConflict("Only a failed OCR document with a stored PDF can be retried.")
    if metadata["ocr_status"] == "REQUIRED_ADAPTER_UNAVAILABLE" and not OCR_ISSUES.intersection(metadata["issues"]):
        raise ReviewConflict("No OCR work is available for this document.")
    if metadata.get("job", {}).get("attempts", 0) >= MAX_ATTEMPTS:
        raise ReviewConflict("The local OCR attempt limit has been reached.")
    enqueue(document)
    document.revision += 1


@dataclass(frozen=True)
class Work:
    case_id: str
    document_id: str
    lease_id: str
    digest: str
    year: str
    client_id: str


class OcrWorker:
    """One background consumer per local server process, with recoverable database leases."""

    def __init__(self, engine: Engine, uploads: Path, provider: OcrProvider, parser: DocumentParser = extract_pdf):
        self.engine = engine
        self.uploads = uploads
        self.provider = provider
        self.parser = parser
        self.wake = asyncio.Event()
        self.stopping = False

    async def run(self) -> None:
        while not self.stopping:
            self.wake.clear()
            try:
                if await run_in_threadpool(self.process_one):
                    continue
            except Exception:
                # The lease is recoverable. Avoid logging SQL parameters or source content.
                LOGGER.error("A local OCR worker iteration failed.")
            try:
                await asyncio.wait_for(self.wake.wait(), 1)
            except TimeoutError:
                pass

    def stop(self) -> None:
        self.stopping = True
        self.wake.set()

    def claim(self) -> Work | None:
        with Session(self.engine) as session:
            waiting = session.execute(select(DocumentRow.id, DocumentRow.case_id, DocumentRow.processing)
                .where(DocumentRow.status == "PROCESSING").order_by(DocumentRow.created_at, DocumentRow.id))
            now = iso_time(utc_now())
            candidate = next((row for row in waiting if available(row.processing["job"], now)), None)
        if candidate is None:
            return None
        with Session(self.engine) as session, session.begin():
            case = session.scalar(case_write_statement(session, select(CaseRow).where(CaseRow.id == candidate.case_id)))
            document = session.get(DocumentRow, candidate.id)
            if case is None or document is None or document.status != "PROCESSING":
                return None
            job = document.processing["job"]
            if not available(job, now):
                return None
            if job["attempts"] >= MAX_ATTEMPTS:
                document.processing = document.processing | {
                    "status": "FAILED", "ocr_status": "FAILED", "issues": ["OCR_INTERRUPTED"],
                    "job": job | {"state": "FAILED"},
                }
                document.status = "FAILED"
                document.revision += 1
                audit(session, case, "system", "OCR_ATTEMPTS_EXHAUSTED", document_id=document.id)
                evaluate(session, case, "system")
                return None
            lease_id = new_id()
            document.processing = document.processing | {
                "ocr_status": "RUNNING",
                "job": {"state": "RUNNING", "attempts": job["attempts"] + 1,
                        "lease_id": lease_id, "lease_until": iso_time(utc_now() + LEASE)},
            }
            return Work(case.id, document.id, lease_id, document.sha256, case.assessment_year, case.client_id)

    def process_one(self) -> bool:
        work = self.claim()
        if work is None:
            return False
        path = self.uploads / work.case_id / f"{work.document_id}.pdf"
        try:
            with path.open("rb") as file:
                data = file.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES or sha256(data).hexdigest() != work.digest:
                raise ValueError("Stored PDF differs from the uploaded file.")
            result = self.parser(data, case_year=work.year, client_id=work.client_id,
                                 document_id=work.document_id, ocr=self.provider)
        except Exception:
            result = None
        self.finish(work, result)
        return True

    def finish(self, work: Work, result: PdfOutcome | None) -> None:
        with Session(self.engine) as session, session.begin():
            case = session.scalar(case_write_statement(session, select(CaseRow).where(CaseRow.id == work.case_id)))
            document = session.get(DocumentRow, work.document_id)
            if case is None or document is None or document.status != "PROCESSING":
                return
            job = document.processing["job"]
            if job.get("lease_id") != work.lease_id:
                return
            if result is None:
                summary = document.processing | {"status": "FAILED", "ocr_status": "FAILED", "issues": ["OCR_FAILED"]}
            else:
                summary = processing_summary(result)
                document.kind, document.assessment_year = result.kind, result.assessment_year
                document.pages, document.signals = result.pages, result.signals
            succeeded = summary["status"] in COMPLETE
            document.processing = summary | {
                "job": {"state": "COMPLETED" if succeeded else "FAILED", "attempts": job["attempts"]},
            }
            document.status = "NEEDS_REVIEW" if succeeded else "FAILED"
            document.revision += 1
            audit(session, case, "system", "OCR_PROCESSED", document_id=document.id,
                  outcome=summary["status"], issues=summary["issues"], attempts=job["attempts"])
            evaluate(session, case, "system")


def available(job: dict, now: str) -> bool:
    return job["state"] == "QUEUED" or (job["state"] == "RUNNING" and job["lease_until"] <= now)

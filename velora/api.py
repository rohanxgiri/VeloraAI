"""FastAPI entry point for the local, synthetic-data-only Velora workspace."""

import asyncio
import json
import logging
import os
import secrets
from contextlib import asynccontextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api_models import (
    AssistantQuery, CaseCreate, ConflictResolution, FieldReview, Identity, Input, KnowledgeIndex, KnowledgeSearch,
    ProfileUpdate, Review, Revision, Role,
)
from .assistant import answer
from .db import (AuditRow, CaseRow, DocumentRow, NotificationRow, WORKSPACE_CLIENT_PREFIX,
                 WorkspaceClientRow, iso_time, new_id, open_database, utc_now)
from .financial_models import (
    CaResolutionRow, ConsolidatedFactRow, FinancialObservationRow, FinancialSnapshotRow, FinancialSourceRow,
    ReconciliationConflictRow, ReconciliationGroupRow,
)
from .jobs import OcrWorker, case_write_statement, enqueue, processing_summary, retry_document
from .knowledge import Knowledge, KnowledgeLimit, Scope
from .migrations import migrate
from .ocr import RapidOcr
from .ollama_local import LocalModelError, LocalOllama, OllamaEmbeddings, OllamaSelector
from .pdf_ingest import COMPLETE, MAX_BYTES, PdfOutcome, extract_pdf, pdf_header
from .reconciliation import latest_snapshot, minor, money
from .return_case import (
    ReturnConflict, context as return_context, credit_events as return_credit_events, declaration_view as return_declaration_view,
    decide as review_return_draft, event_view as return_event_view,
    draft_status as return_draft_status, draft_view as return_draft_view, generate as generate_return_draft,
    readiness as return_readiness, record_declaration as record_return_details, review_events as return_review_events,
    summary as return_draft_summary,
)
from .return_inputs import DraftDecision, ReturnDeclarationWrite
from .return_evidence import evidence_status as return_evidence_status
from .return_models import ReturnDeclarationRow, ReturnDraftRow, ReturnReviewRow
from .return_outputs import (
    DraftHistory, ReturnDraft, ReturnExportCapabilities, ReturnFieldDetail, ReturnReadiness, ReturnValidationView,
)
from .return_report import render_pdf as render_return_pdf, summary_text as return_summary_text
from .return_privacy import private_field_view
from .official_capability import capability as return_export_capability
from . import official_export
from .official_inputs import OfficialExportRequest, TaxpayerConfirmation
from .official_models import OfficialExportRow
from .structured import document_fields
from .tax_case import (
    computation_view, context as tax_context, current_sources, latest_computation, latest_declaration,
    readiness as tax_readiness, review_status, source_refs,
)
from .tax_inputs import ComputationReview, DeclarationWrite
from .tax_explain import official_citations
from .tax_models import TaxComputationRow, TaxDeclarationRow, TaxReviewRow
from .tax_rules import AY, VERSION as TAX_RULESET
from .workflow import ReviewConflict, apply_field_review, apply_review, audit, evaluate
from .workspace import (
    ActivityItem, AssistantReply, CaseDetail, CaseView, ClientCreate, ClientSearch, ClientSummary, DocumentSummary,
    Page, SafeProfileUpdate, WorkspaceCase, WorkspaceCounts, WorkspaceSession, case_query, case_summary, client_ids,
    client_summary, directory_query,
)

LOGGER = logging.getLogger(__name__)
MAX_FILES = 10
MAX_BATCH_BYTES = 40 * 1024 * 1024
MAX_JSON_BYTES = 64 * 1024
bearer = HTTPBearer(auto_error=False)


class PrincipalConfig(Input):
    id: Identity
    role: Role
    token: str


@dataclass(frozen=True)
class Principal:
    id: str
    role: Role


@dataclass
class PreparedUpload:
    name: str
    size: int
    data: bytes
    digest: str | None
    processing: PdfOutcome | None


def configure_knowledge(engine) -> Knowledge:
    transport = LocalOllama(os.environ.get("VELORA_OLLAMA_ORIGIN", "http://127.0.0.1:11434"))
    embedding_name = os.environ.get("VELORA_EMBEDDING_MODEL", "qwen3-embedding:0.6b")
    knowledge = Knowledge(OllamaEmbeddings(transport, embedding_name), OllamaSelector(transport))
    with Session(engine) as session, session.begin():
        knowledge.seed_official(session)
    return knowledge


def load_principals() -> dict[bytes, Principal]:
    try:
        config = json.loads(os.environ["VELORA_DEV_PRINCIPALS"])
        if not isinstance(config, list) or not config:
            raise ValueError
        principals: dict[bytes, Principal] = {}
        identities: set[str] = set()
        for entry in config:
            item = PrincipalConfig.model_validate(entry)
            if item.id.startswith(WORKSPACE_CLIENT_PREFIX):
                raise ValueError
            if len(item.token) < 32 or not item.token.isascii() or not item.token.isalnum():
                raise ValueError
            digest = sha256(item.token.encode("ascii")).digest()
            if digest in principals or item.id in identities:
                raise ValueError
            principals[digest] = Principal(item.id, item.role)
            identities.add(item.id)
        if {principal.role for principal in principals.values()} != {"CA", "CLIENT"}:
            raise ValueError
        return principals
    except (KeyError, TypeError, ValueError):
        raise RuntimeError("Configure VELORA_DEV_PRINCIPALS with distinct local CA and CLIENT tokens.") from None


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.environ.get("VELORA_DEV_MODE") != "1":
        raise RuntimeError("Set VELORA_DEV_MODE=1 for local synthetic data.")
    app.state.principals = load_principals()
    database_url = os.environ.get("VELORA_DATABASE_URL")
    if database_url:
        try:
            url = make_url(database_url)
            if (url.drivername != "postgresql+psycopg" or url.host not in {"127.0.0.1", "::1", "localhost"}
                    or {"host", "hostaddr", "service"} & url.query.keys()):
                raise ValueError
        except Exception:
            raise RuntimeError("VELORA_DATABASE_URL must use postgresql+psycopg with a loopback host.") from None
    elif os.environ.get("VELORA_DEV_SQLITE") != "1":
        raise RuntimeError("Set VELORA_DATABASE_URL or explicitly enable the development SQLite fallback.")
    data_dir = Path(os.environ.get("VELORA_DATA_DIR", ".velora-dev")).resolve()
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    app.state.uploads = data_dir / "uploads"
    app.state.uploads.mkdir(mode=0o700, exist_ok=True)
    engine = open_database(database_url, data_dir)
    worker = None
    worker_task = None
    try:
        use_knowledge = os.environ.get("VELORA_ENABLE_RAG") == "1"
        migrate(engine, vector=use_knowledge)
        app.state.engine = engine
        app.state.knowledge = await run_in_threadpool(configure_knowledge, engine) if use_knowledge else None
        if not database_url:
            LOGGER.warning("Using development-only SQLite storage.")
        provider = os.environ.get("VELORA_OCR_PROVIDER", "none").lower()
        if provider == "rapidocr":
            try:
                ocr = await run_in_threadpool(RapidOcr)
            except (ImportError, RuntimeError) as error:
                raise RuntimeError("Install requirements-ocr.txt before enabling RapidOCR.") from error
            worker = OcrWorker(engine, app.state.uploads, ocr)
            worker_task = asyncio.create_task(worker.run())
        elif provider != "none":
            raise RuntimeError("VELORA_OCR_PROVIDER must be none or rapidocr.")
        app.state.ocr_worker = worker
        yield
    finally:
        if worker_task:
            worker.stop()
            await worker_task
        engine.dispose()


app = FastAPI(title="Velora AI", version="0.5.0", lifespan=lifespan,
              description="Local synthetic evidence, tax computation, and internal return preparation.",
              max_body_size=MAX_BATCH_BYTES,
              telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False})


@app.middleware("http")
async def private_workspace_responses(request: Request, call_next):
    response = await call_next(request)
    if "authorization" in request.headers or request.url.path.startswith("/workspace/"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, error: RequestValidationError):
    # Omit echoed input and validator context, which can contain document or profile data.
    return JSONResponse({"detail": [{key: item[key] for key in ("loc", "type", "msg")}
                                    for item in error.errors()]}, status_code=422)


def authenticate(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> Principal:
    if credentials:
        candidate = sha256(credentials.credentials.encode()).digest()
        for digest, principal in request.app.state.principals.items():
            if secrets.compare_digest(candidate, digest):
                return principal
    raise HTTPException(401, "A valid local bearer token is required.", headers={"WWW-Authenticate": "Bearer"})


Actor = Annotated[Principal, Depends(authenticate)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def require_ca(actor: Principal) -> None:
    if actor.role != "CA":
        raise HTTPException(403, "This operation requires the assigned CA.")


def case_for(session: Session, case_id: UUID, actor: Principal, *, write: bool = False) -> CaseRow:
    identity = CaseRow.ca_id if actor.role == "CA" else CaseRow.client_id
    statement = select(CaseRow).where(CaseRow.id == str(case_id), identity == actor.id)
    if write:
        statement = case_write_statement(session, statement)
    case = session.scalar(statement)
    if case is None:
        raise HTTPException(404, "Case not found.")
    return case


def document_for(session: Session, case: CaseRow, document_id: UUID) -> DocumentRow:
    document = session.scalar(select(DocumentRow).where(
        DocumentRow.id == str(document_id), DocumentRow.case_id == case.id
    ))
    if document is None:
        raise HTTPException(404, "Document not found.")
    return document


def case_view(case: CaseRow) -> dict:
    return {
        "id": case.id, "client_id": case.client_id, "ca_id": case.ca_id,
        "assessment_year": case.assessment_year, "target_form": case.target_form,
        "profile": case.facts, "profile_revision": case.profile_revision,
        "created_at": iso_time(case.created_at),
    }


def document_view(doc: DocumentRow, *, details: bool = False) -> dict:
    result = {
        "id": doc.id, "original_name": doc.original_name, "size_bytes": doc.size,
        "kind": doc.kind, "assessment_year": doc.assessment_year, "status": doc.status,
        "processing_status": doc.processing["status"], "ocr_status": doc.processing["ocr_status"],
        "issue_codes": doc.processing["issues"], "revision": doc.revision, "created_at": iso_time(doc.created_at),
    }
    if details:
        processing = dict(doc.processing)
        processing["fields"] = document_fields(doc)
        if "job" in processing:
            job = processing["job"]
            processing["job"] = {key: job[key] for key in ("state", "attempts")}
        result.update(processing=processing | {"pages": doc.pages, "signals": doc.signals},
                      review=doc.review, file_available=doc.stored, sha256=doc.sha256)
    return result


def notification_view(row: NotificationRow) -> dict:
    return {
        "id": row.id, "case_id": row.case_id, "code": row.code, "key": row.subject,
        "recipient_role": row.recipient_role, "recipient_id": row.recipient_id,
        "message": row.message, "context": row.context, "status": row.status,
        "created_at": iso_time(row.created_at), "updated_at": iso_time(row.updated_at),
        "acknowledged_at": iso_time(row.acknowledged_at), "resolved_at": iso_time(row.resolved_at),
    }


def page_of(session: Session, statement, view, limit: int, offset: int) -> dict:
    rows = session.scalars(statement.offset(offset).limit(limit + 1)).all()
    return {"items": [view(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None}


@app.get("/health")
def health(request: Request) -> dict:
    engine = request.app.state.engine
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(503, "Case storage is unavailable.") from None
    return {"status": "ok", "mode": "LOCAL_SYNTHETIC_ONLY",
            "ocr_provider": request.app.state.ocr_worker.provider.version if request.app.state.ocr_worker else None,
            "knowledge": request.app.state.knowledge.description if request.app.state.knowledge else None,
            "database": "POSTGRESQL" if engine.dialect.name == "postgresql" else "SQLITE_DEVELOPMENT_ONLY"}


@app.get("/workspace/session", response_model=WorkspaceSession)
def workspace_session(actor: Actor) -> dict:
    require_ca(actor)
    return {"id": actor.id, "role": actor.role, "mode": "LOCAL_SYNTHETIC_ONLY"}


@app.get("/workspace/counts", response_model=WorkspaceCounts)
def workspace_counts(request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        return {"clients": session.scalar(select(func.count()).select_from(client_ids(actor.id))),
                "cases": session.scalar(select(func.count()).select_from(CaseRow).where(CaseRow.ca_id == actor.id))}


@app.get("/workspace/clients", response_model=Page[ClientSummary])
def list_workspace_clients(request: Request, actor: Actor,
                           has_cases: bool | None = None, limit: Limit = 30, offset: Offset = 0) -> dict:
    return workspace_clients_page(request, actor, "", has_cases, limit, offset)


@app.post("/workspace/clients/search", response_model=Page[ClientSummary], max_body_size=MAX_JSON_BYTES)
def search_workspace_clients(payload: ClientSearch, request: Request, actor: Actor,
                             has_cases: bool | None = None, limit: Limit = 30, offset: Offset = 0) -> dict:
    return workspace_clients_page(request, actor, payload.name_or_reference, has_cases, limit, offset)


def workspace_clients_page(request: Request, actor: Principal, search: str,
                           has_cases: bool | None, limit: int, offset: int) -> dict:
    require_ca(actor)
    statement, client_id, name, case_count = directory_query(actor.id)
    if search:
        statement = statement.where(name.icontains(search, autoescape=True) | client_id.icontains(search, autoescape=True))
    if has_cases is not None:
        statement = statement.where((case_count > 0) if has_cases else case_count.is_(None))
    statement = statement.order_by(func.lower(name), client_id)
    with Session(request.app.state.engine) as session:
        rows = session.execute(statement.offset(offset).limit(limit + 1)).all()
        return {"items": [client_summary(row) for row in rows[:limit]],
                "next_offset": offset + limit if len(rows) > limit else None}


@app.post("/workspace/clients", response_model=ClientSummary, status_code=201, max_body_size=MAX_JSON_BYTES)
def create_workspace_client(payload: ClientCreate, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    if payload.principal_id and Principal(payload.principal_id, "CLIENT") not in request.app.state.principals.values():
        raise HTTPException(422, "Select a configured local client.")
    client_id = payload.principal_id or WORKSPACE_CLIENT_PREFIX + new_id()
    statement, identity, _, _ = directory_query(actor.id)
    try:
        with Session(request.app.state.engine) as session, session.begin():
            session.add(WorkspaceClientRow(id=client_id, ca_id=actor.id, display_name=payload.display_name))
            session.flush()
            return client_summary(session.execute(statement.where(identity == client_id)).one())
    except IntegrityError:
        raise HTTPException(409, "This local client already has a directory entry.") from None


@app.get("/workspace/clients/{client_id}", response_model=ClientSummary)
def get_workspace_client(client_id: Identity, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    statement, identity, _, _ = directory_query(actor.id)
    with Session(request.app.state.engine) as session:
        row = session.execute(statement.where(identity == client_id)).one_or_none()
        if row is None:
            raise HTTPException(404, "Client not found.")
        return client_summary(row)


@app.get("/workspace/cases", response_model=Page[WorkspaceCase])
def list_workspace_cases(request: Request, actor: Actor, client_id: Identity | None = None,
                         limit: Annotated[int, Query(ge=1, le=50)] = 25, offset: Offset = 0) -> dict:
    require_ca(actor)
    statement, _ = case_query(actor.id)
    if client_id is not None:
        statement = statement.where(CaseRow.client_id == client_id)
    with Session(request.app.state.engine) as session:
        rows = session.execute(statement.order_by(CaseRow.created_at.desc(), CaseRow.id)
                               .offset(offset).limit(limit + 1)).all()
        return {"items": [case_summary(session, case, name) for case, name in rows[:limit]],
                "next_offset": offset + limit if len(rows) > limit else None}


@app.get("/workspace/cases/{case_id}", response_model=CaseDetail)
def get_workspace_case(case_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    statement, _ = case_query(actor.id)
    with Session(request.app.state.engine) as session:
        row = session.execute(statement.where(CaseRow.id == str(case_id))).one_or_none()
        if row is None:
            raise HTTPException(404, "Case not found.")
        return case_summary(session, *row, detail=True)


@app.get("/workspace/activity", response_model=Page[ActivityItem])
def workspace_activity(request: Request, actor: Actor,
                       kind: Literal["AUDIT", "NOTIFICATIONS"] = "AUDIT", case_id: UUID | None = None,
                       client_id: Identity | None = None,
                       limit: Limit = 20, offset: Offset = 0) -> dict:
    require_ca(actor)
    model = AuditRow if kind == "AUDIT" else NotificationRow
    occurred = AuditRow.created_at if kind == "AUDIT" else NotificationRow.updated_at
    name = func.coalesce(WorkspaceClientRow.display_name, CaseRow.client_id)
    statement = (select(model, name, occurred).join(CaseRow, CaseRow.id == model.case_id)
                 .outerjoin(WorkspaceClientRow, (WorkspaceClientRow.id == CaseRow.client_id)
                            & (WorkspaceClientRow.ca_id == CaseRow.ca_id)).where(CaseRow.ca_id == actor.id))
    if kind == "AUDIT":
        statement = statement.where(~AuditRow.event.startswith("NOTIFICATION_"))
    else:
        statement = statement.where(NotificationRow.recipient_id == actor.id, NotificationRow.recipient_role == "CA",
                                    NotificationRow.status != "RESOLVED")
    if client_id is not None:
        statement = statement.where(CaseRow.client_id == client_id)
    with Session(request.app.state.engine) as session:
        if case_id is not None:
            case_for(session, case_id, actor)
            statement = statement.where(CaseRow.id == str(case_id))
        rows = session.execute(statement.order_by(occurred.desc(), model.id.desc()).offset(offset).limit(limit + 1)).all()
        return {"items": [{"id": str(row.id), "case_id": row.case_id, "client_name": display_name,
                           "created_at": iso_time(timestamp),
                           "event": row.event if kind == "AUDIT" else row.code,
                           "message": None if kind == "AUDIT" else row.message,
                           "acknowledged": None if kind == "AUDIT" else row.acknowledged_at is not None}
                          for row, display_name, timestamp in rows[:limit]],
                "next_offset": offset + limit if len(rows) > limit else None}


@app.post("/cases", response_model=CaseView, status_code=201, max_body_size=MAX_JSON_BYTES)
def create_case(payload: CaseCreate, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    principals = request.app.state.principals.values()
    try:
        with Session(request.app.state.engine) as session, session.begin():
            if (Principal(payload.client_id, "CLIENT") not in principals
                    and session.get(WorkspaceClientRow, (actor.id, payload.client_id)) is None):
                raise HTTPException(422, "Select a configured local client or a client in your workspace.")
            case = CaseRow(ca_id=actor.id, client_id=payload.client_id, assessment_year=payload.assessment_year,
                           target_form=payload.target_form, facts=payload.model_dump(
                               exclude={"client_id", "assessment_year", "target_form"}))
            session.add(case)
            session.flush()
            audit(session, case, actor.id, "CASE_CREATED", profile_revision=case.profile_revision, facts=case.facts)
            evaluate(session, case, actor.id)
            return case_view(case)
    except IntegrityError:
        raise HTTPException(409, "A case already exists for this client, assessment year, form, and CA.") from None


@app.get("/cases/{case_id}")
def get_case(case_id: UUID, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session:
        return case_view(case_for(session, case_id, actor))


@app.patch("/cases/{case_id}/profile", max_body_size=MAX_JSON_BYTES)
def update_profile(case_id: UUID, payload: ProfileUpdate, request: Request, actor: Actor) -> dict:
    return write_profile(case_id, payload, request, actor)


@app.patch("/workspace/cases/{case_id}/profile", response_model=CaseDetail, max_body_size=MAX_JSON_BYTES)
def update_workspace_profile(case_id: UUID, payload: SafeProfileUpdate, request: Request, actor: Actor) -> dict:
    return write_profile(case_id, payload, request, actor, workspace=True)


def write_profile(case_id: UUID, payload: ProfileUpdate | SafeProfileUpdate, request: Request, actor: Principal,
                  *, workspace: bool = False) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        if payload.expected_revision != case.profile_revision:
            raise HTTPException(409, "Fetch the current profile revision before updating it.")
        changes = payload.model_dump(exclude_unset=True, exclude={"expected_revision"})
        previous = {key: case.facts[key] for key in changes}
        case.facts = case.facts | changes
        case.profile_revision += 1
        audit(session, case, actor.id, "PROFILE_UPDATED", previous=previous, changes=changes,
              profile_revision=case.profile_revision)
        evaluate(session, case, actor.id)
        if workspace:
            client = session.get(WorkspaceClientRow, (actor.id, case.client_id))
            return case_summary(session, case, client.display_name if client else case.client_id, detail=True)
        return case_view(case)


def prepare_upload(file: UploadFile, case_year: str, client_id: str) -> PreparedUpload:
    name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(character for character in name if character.isprintable())[:255] or "upload.pdf"
    data = file.file.read(MAX_BYTES + 1)
    size = file.size if file.size is not None else len(data)
    if len(data) > MAX_BYTES:
        return PreparedUpload(name, size, b"", None, None)
    result = extract_pdf(data, case_year=case_year, client_id=client_id, document_id=new_id())
    return PreparedUpload(name, size, data, sha256(data).hexdigest(), result)


def store_pdf(folder: Path, doc_id: str, data: bytes) -> None:
    folder.mkdir(mode=0o700, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=folder, delete=False) as file:
            temporary = Path(file.name)
            file.write(data)
        temporary.replace(folder / f"{doc_id}.pdf")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save_batch(request: Request, case_id: UUID, actor: Principal, uploads: list[PreparedUpload]) -> dict:
    written: list[Path] = []
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        folder = request.app.state.uploads / case.id
        results = []
        try:
            for item in uploads:
                doc_id = session.scalar(select(DocumentRow.id).where(
                    DocumentRow.case_id == case.id, DocumentRow.sha256 == item.digest
                )) if item.digest is not None else None
                if item.processing is None:
                    audit(session, case, actor.id, "UPLOAD_REJECTED", code="FILE_SIZE_LIMIT", size_bytes=item.size)
                    results.append({"outcome": "REJECTED", "code": "FILE_SIZE_LIMIT", "original_name": item.name})
                    continue
                if doc_id:
                    audit(session, case, actor.id, "DUPLICATE_UPLOAD", document_id=doc_id)
                    results.append({"outcome": "DUPLICATE", "document_id": doc_id, "original_name": item.name})
                    continue
                processed = item.processing
                document = DocumentRow(
                    id=processed.document_id, case_id=case.id, sha256=item.digest, original_name=item.name, size=item.size,
                    stored=pdf_header(item.data), processing=processing_summary(processed),
                    pages=processed.pages, signals=processed.signals,
                    kind=processed.kind,
                    assessment_year=processed.assessment_year,
                    status="NEEDS_REVIEW" if processed.status in COMPLETE else "FAILED",
                )
                if processed.status == "OCR_REQUIRED" and request.app.state.ocr_worker:
                    enqueue(document)
                if document.stored:
                    store_pdf(folder, document.id, item.data)
                    written.append(folder / f"{document.id}.pdf")
                session.add(document)
                session.flush()
                audit(session, case, actor.id, "DOCUMENT_PROCESSED", document_id=document.id,
                      status=processed.status, ocr_status=document.processing["ocr_status"],
                      issues=processed.issues, parser=processed.parser)
                results.append({"outcome": "CREATED", "document_id": document.id, **document_view(document)})
            evaluate(session, case, actor.id)
            session.flush()
        except Exception:
            for path in written:
                path.unlink(missing_ok=True)
            raise
        # Keep completed files if commit fails ambiguously. No file is reachable without its row.
        return {"case_id": case.id, "results": results, "readiness": case.snapshot["readiness"]}


MULTIPART = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["files"], "properties": {
        "files": {"type": "array", "minItems": 1, "maxItems": MAX_FILES,
                  "items": {"type": "string", "format": "binary"}}
    }
}}}}}


def intake_context(request: Request, case_id: UUID, actor: Principal) -> tuple[str, str]:
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        return case.assessment_year, case.client_id


@app.post("/cases/{case_id}/documents/batch", openapi_extra=MULTIPART)
async def upload_batch(case_id: UUID, request: Request, actor: Actor) -> dict:
    year, client_id = await run_in_threadpool(intake_context, request, case_id, actor)
    content_type = request.headers.get("content-type", "").split(";", 1)[0].lower().strip()
    if content_type != "multipart/form-data":
        raise HTTPException(415, "Send multipart/form-data with repeated files parts.")
    try:
        async with request.form(max_files=MAX_FILES, max_fields=0) as form:
            files = form.getlist("files")
            if not files or len(list(form.multi_items())) != len(files):
                raise HTTPException(422, "Send between one and ten PDF files as files parts.")
            if any(not isinstance(file, UploadFile) for file in files):
                raise HTTPException(422, "Each files part must be an uploaded file.")
            prepared = [await run_in_threadpool(prepare_upload, file, year, client_id) for file in files]
    except StarletteHTTPException as error:
        if error.status_code == 400:
            raise HTTPException(400, "Invalid multipart request or too many files.") from None
        raise
    result = await run_in_threadpool(save_batch, request, case_id, actor, prepared)
    if request.app.state.ocr_worker:
        request.app.state.ocr_worker.wake.set()
    return result


@app.get("/cases/{case_id}/documents", response_model=Page[DocumentSummary])
def list_documents(case_id: UUID, request: Request, actor: Actor, limit: Limit = 50, offset: Offset = 0) -> dict:
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        query = select(DocumentRow).where(DocumentRow.case_id == case.id).order_by(DocumentRow.created_at, DocumentRow.id)
        return page_of(session, query, document_view, limit, offset)


@app.get("/cases/{case_id}/documents/{document_id}")
def get_document(case_id: UUID, document_id: UUID, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        return document_view(document_for(session, case, document_id), details=actor.role == "CA")


@app.get("/cases/{case_id}/documents/{document_id}/file", response_class=FileResponse)
def get_file(case_id: UUID, document_id: UUID, request: Request, actor: Actor) -> FileResponse:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        document = document_for(session, case, document_id)
        path = request.app.state.uploads / case.id / f"{document.id}.pdf"
        if not document.stored:
            raise HTTPException(404, "This upload has no stored PDF.")
        if not path.is_file():
            raise HTTPException(503, "The stored PDF is unavailable.")
        return FileResponse(path, media_type="application/pdf", filename=document.original_name,
                            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@app.post("/cases/{case_id}/documents/{document_id}/review", max_body_size=MAX_JSON_BYTES)
def review_document(case_id: UUID, document_id: UUID, payload: Review, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        document = document_for(session, case, document_id)
        try:
            review = apply_review(document, case, payload, actor.id)
        except ReviewConflict as error:
            raise HTTPException(409, str(error)) from None
        audit(session, case, actor.id, "DOCUMENT_REVIEWED", document_id=document.id, review=review)
        evaluate(session, case, actor.id)
        return document_view(document, details=True)


@app.patch("/cases/{case_id}/documents/{document_id}/fields", max_body_size=MAX_JSON_BYTES)
def review_fields(case_id: UUID, document_id: UUID, payload: FieldReview, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        document = document_for(session, case, document_id)
        try:
            changes = apply_field_review(document, payload)
        except ReviewConflict as error:
            raise HTTPException(409, str(error)) from None
        audit(session, case, actor.id, "FIELDS_REVIEWED", document_id=document.id,
              revision=document.revision, changes=changes)
        evaluate(session, case, actor.id)
        return document_view(document, details=True)


@app.post("/cases/{case_id}/documents/{document_id}/ocr/retry", status_code=202, max_body_size=MAX_JSON_BYTES)
def retry_ocr(case_id: UUID, document_id: UUID, payload: Revision, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        document = document_for(session, case, document_id)
        if request.app.state.ocr_worker is None:
            raise HTTPException(409, "Enable the local OCR provider before retrying.")
        try:
            retry_document(document, payload.expected_revision)
        except ReviewConflict as error:
            raise HTTPException(409, str(error)) from None
        audit(session, case, actor.id, "OCR_RETRY_REQUESTED", document_id=document.id)
        evaluate(session, case, actor.id)
        return document_view(document)


@app.get("/cases/{case_id}/readiness")
def get_readiness(case_id: UUID, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        snapshot = case.snapshot
        if snapshot.get("tax_workflow_active"):
            state = tax_readiness(session, tax_context(session, case))
            state["return_generation_ready"] = case.assessment_year == AY and state["stage"] == "COMPUTATION_APPROVED"
            if actor.role != "CA":
                state = public_tax_readiness(state)
            snapshot = snapshot | {"tax_workflow": state, "tax_computation_ready": state["tax_computation_ready"]}
        if snapshot.get("return_workflow_active"):
            return_state, _ = return_readiness(session, case)
            snapshot = snapshot | {"return_workflow": return_state,
                                   "finalization_blockers": ["OFFICIAL_EXPORT_UNVERIFIED", "FILING_NOT_IMPLEMENTED"]}
        if actor.role == "CA":
            return snapshot
        visible = [finding for finding in snapshot["blockers"] if "CLIENT" in finding["recipients"]]
        if len(visible) != len(snapshot["blockers"]):
            visible.append({"code": "CA_ACTION_PENDING", "message": "The assigned CA has items to review."})
        return snapshot | {"blockers": visible}


@app.get("/cases/{case_id}/notifications")
def get_notifications(case_id: UUID, request: Request, actor: Actor,
                      limit: Limit = 50, offset: Offset = 0) -> dict:
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        query = select(NotificationRow).where(NotificationRow.case_id == case.id,
                                              NotificationRow.recipient_role == actor.role,
                                              NotificationRow.recipient_id == actor.id).order_by(
            NotificationRow.created_at, NotificationRow.id
        )
        return page_of(session, query, notification_view, limit, offset)


@app.post("/cases/{case_id}/notifications/{notification_id}/acknowledge")
def acknowledge(case_id: UUID, notification_id: UUID, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        row = session.scalar(select(NotificationRow).where(
            NotificationRow.id == str(notification_id), NotificationRow.case_id == case.id,
            NotificationRow.recipient_role == actor.role, NotificationRow.recipient_id == actor.id,
        ))
        if row is None:
            raise HTTPException(404, "Notification not found.")
        if row.acknowledged_at is None:
            row.acknowledged_at = row.updated_at = utc_now()
            audit(session, case, actor.id, "NOTIFICATION_ACKNOWLEDGED", notification_id=row.id)
        return notification_view(row)


@app.get("/cases/{case_id}/audit")
def get_audit(case_id: UUID, request: Request, actor: Actor, limit: Limit = 50, offset: Offset = 0) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        query = select(AuditRow).where(AuditRow.case_id == case.id).order_by(AuditRow.id)
        return page_of(session, query, lambda row: {
            "id": row.id, "actor_id": row.actor_id, "event": row.event, "details": row.details,
            "created_at": iso_time(row.created_at),
        }, limit, offset)


def financial_profile(session: Session, case: CaseRow) -> dict:
    snapshot = latest_snapshot(session, case.id)
    if snapshot:
        if case.snapshot.get("tax_workflow_active"):
            state = tax_readiness(session, tax_context(session, case, snapshot))
            return snapshot.profile | {"tax_computation_ready": state["tax_computation_ready"],
                                       "tax_computation_blockers": [item["key"] for item in state["issues"]]}
        return snapshot.profile
    return {"case_id": case.id, "assessment_year": case.assessment_year, "snapshot_version": None,
            "reconciliation_status": "NOT_RUN", "tax_computation_ready": False, "totals": {},
            "tax_computation_blockers": ["FINANCIAL_RECONCILIATION_REQUIRED"]}


@app.get("/cases/{case_id}/financial-profile")
def get_financial_profile(case_id: UUID, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session:
        return financial_profile(session, case_for(session, case_id, actor))


@app.post("/cases/{case_id}/reconciliation/run", max_body_size=MAX_JSON_BYTES)
def run_reconciliation(case_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        evaluate(session, case, actor.id)
        return financial_profile(session, case)


def observation_view(row: FinancialObservationRow) -> dict:
    return {"id": row.id, "source_id": row.source_id, "category": row.category, "field": row.field,
            "value": money(row.amount_minor), "currency": row.currency, "attributes": row.attributes,
            "evidence": row.evidence}


@app.get("/cases/{case_id}/reconciliation")
def get_reconciliation(case_id: UUID, request: Request, actor: Actor,
                       limit: Limit = 50, offset: Offset = 0,
                       version: Annotated[int | None, Query(ge=1)] = None) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        snapshot = (latest_snapshot(session, case.id) if version is None else session.scalar(
            select(FinancialSnapshotRow).where(FinancialSnapshotRow.case_id == case.id,
                                               FinancialSnapshotRow.version == version)
        ))
        if snapshot is None and version is not None:
            raise HTTPException(404, "Financial snapshot not found.")
        if snapshot is None:
            return {"profile": financial_profile(session, case), "snapshot_id": None}

        def page(model, view):
            statement = select(model).where(model.snapshot_id == snapshot.id).order_by(model.id)
            return page_of(session, statement, view, limit, offset)

        history_query = select(CaResolutionRow).where(CaResolutionRow.case_id == case.id).order_by(
            CaResolutionRow.created_at.desc(), CaResolutionRow.id
        )
        return {
            "profile": snapshot.profile, "snapshot_id": snapshot.id,
            "sources": page(FinancialSourceRow, lambda row: {
                "id": row.id, "document_id": row.document_id, "document_revision": row.document_revision,
                "checksum": row.checksum, "kind": row.kind,
            }),
            "observations": page(FinancialObservationRow, observation_view),
            "groups": page(ReconciliationGroupRow, lambda row: {
                "id": row.id, "identity": row.identity, "observation_ids": row.observation_ids,
            }),
            "facts": page(ConsolidatedFactRow, lambda row: {
                "id": row.id, "group_id": row.group_id, "value": money(row.amount_minor),
                "currency": row.currency, "method": row.method, "provenance": row.provenance,
            }),
            "conflicts": page(ReconciliationConflictRow, lambda row: {
                "id": row.id, "key": row.key, "code": row.code, "category": row.category,
                "reason": row.reason, "status": row.status, "severity": row.severity,
                "assigned_ca": row.assigned_ca, "observation_ids": row.observation_ids,
            }),
            "resolutions": page_of(session, history_query, lambda row: {
                "id": row.id, "conflict_id": row.conflict_id, "conflict_key": row.conflict_key,
                "observation_id": row.observation_id, "action": row.action, "value": money(row.amount_minor),
                "reason": row.reason, "actor_id": row.actor_id, "created_at": iso_time(row.created_at),
            }, limit, offset),
        }


@app.post("/cases/{case_id}/reconciliation/{conflict_id}/resolve", max_body_size=MAX_JSON_BYTES)
def resolve_conflict(case_id: UUID, conflict_id: UUID, payload: ConflictResolution, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        snapshot = latest_snapshot(session, case.id)
        if snapshot is None or snapshot.version != payload.expected_version:
            raise HTTPException(409, "Fetch the latest financial snapshot before resolving conflicts.")
        conflict = session.scalar(select(ReconciliationConflictRow).where(
            ReconciliationConflictRow.snapshot_id == snapshot.id, ReconciliationConflictRow.id == str(conflict_id)
        ))
        if conflict is None:
            raise HTTPException(404, "Current reconciliation conflict not found.")
        if conflict.code != "AMOUNT_MISMATCH" or conflict.status != "OPEN":
            raise HTTPException(409, "Resolve this conflict by reviewing the source evidence or profile.")
        candidate = str(payload.observation_id)
        source = session.get(FinancialObservationRow, candidate) if candidate in conflict.observation_ids else None
        if source is None or source.snapshot_id != snapshot.id or source.amount_minor is None:
            raise HTTPException(422, "Select an available observation in this conflict.")
        resolution = CaResolutionRow(id=new_id(), case_id=case.id, conflict_id=conflict.id, conflict_key=conflict.key,
                                     signature=conflict.signature, action=payload.action, observation_id=source.id,
                                     amount_minor=minor(payload.amount) if payload.amount else source.amount_minor,
                                     reason=payload.reason, actor_id=actor.id)
        session.add(resolution)
        audit(session, case, actor.id, "RECONCILIATION_CONFLICT_RESOLVED", conflict_id=conflict.id,
              resolution_id=resolution.id, reason=payload.reason, action=payload.action)
        evaluate(session, case, actor.id)
        return financial_profile(session, case)


def public_tax_readiness(state: dict) -> dict:
    return {key: value for key, value in state.items() if key != "issues"} | {
        "ca_actions_pending": bool(state["issues"]) or state["stage"] == "COMPUTATION_AWAITING_CA_REVIEW"
    }


def tax_eligibility_view(session: Session, case: CaseRow, actor: Principal) -> dict:
    current = tax_context(session, case)
    result = current.evaluate(current.declarations.get("regime"))
    state = tax_readiness(session, current, result)
    state["return_generation_ready"] = case.assessment_year == AY and state["stage"] == "COMPUTATION_APPROVED"
    if actor.role == "CA":
        forms = result["candidate_forms"]
        evidence = {"missing_financial_evidence": current.financial_profile.get("missing_evidence", []),
                    "unresolved_conflicts": current.financial_profile.get("unresolved_conflicts", []),
                    "declaration_sources": source_refs(current.declaration.record) if current.declaration else [],
                    "stale_declaration_source_ids": current.invalid_sources}
    else:
        forms = [{key: item[key] for key in ("form", "status")} for item in result["candidate_forms"]]
        state, evidence = public_tax_readiness(state), {}
    return {"assessment_year": case.assessment_year, "target_form": case.target_form,
            "candidate_forms": forms, "readiness": state, **evidence}


@app.get("/cases/{case_id}/tax/eligibility")
def get_tax_eligibility(case_id: UUID, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session:
        return tax_eligibility_view(session, case_for(session, case_id, actor), actor)


@app.post("/cases/{case_id}/tax/eligibility", max_body_size=MAX_JSON_BYTES)
def evaluate_tax_eligibility(case_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        evaluate(session, case, actor.id, activate_tax=True)
        return tax_eligibility_view(session, case, actor)


@app.get("/cases/{case_id}/tax/readiness")
def get_tax_readiness(case_id: UUID, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        state = tax_readiness(session, tax_context(session, case))
        state["return_generation_ready"] = case.assessment_year == AY and state["stage"] == "COMPUTATION_APPROVED"
        return state if actor.role == "CA" else public_tax_readiness(state)


@app.get("/cases/{case_id}/tax/declarations")
def list_tax_declarations(case_id: UUID, request: Request, actor: Actor, limit: Limit = 25, offset: Offset = 0) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        rows = select(TaxDeclarationRow).where(TaxDeclarationRow.case_id == case.id).order_by(TaxDeclarationRow.version.desc())
        return page_of(session, rows, lambda row: {
            "version": row.version, "recorded_by": row.actor_id, "created_at": iso_time(row.created_at), **row.record,
        }, limit, offset)


@app.put("/cases/{case_id}/tax/declarations", max_body_size=MAX_JSON_BYTES)
def record_tax_declaration(case_id: UUID, payload: DeclarationWrite, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        previous = latest_declaration(session, case)
        version = previous.version if previous else 0
        record = payload.model_dump(mode="json", exclude={"expected_version"})
        if current_sources(session, case, source_refs(record)):
            raise HTTPException(409, "Declaration sources must be current, CA-verified pages in this case.")
        record_digest = sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        if previous is None or previous.digest != record_digest:
            if payload.expected_version != version:
                raise HTTPException(409, "Fetch the current declaration version before updating it.")
            session.add(TaxDeclarationRow(case_id=case.id, version=version + 1, digest=record_digest,
                                          actor_id=actor.id, record=record))
            session.flush()
            audit(session, case, actor.id, "TAX_DECLARATIONS_RECORDED", version=version + 1)
        evaluate(session, case, actor.id, activate_tax=True)
        return tax_eligibility_view(session, case, actor)


@app.get("/cases/{case_id}/tax/regimes")
def compare_tax_regimes(case_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        current = tax_context(session, case_for(session, case_id, actor))
        return {"elected_regime": current.declarations.get("regime"), "rules_version": TAX_RULESET,
                "comparisons": {regime: current.evaluate(regime) for regime in ("NEW", "OLD")}}


@app.post("/cases/{case_id}/tax/computations", max_body_size=MAX_JSON_BYTES)
def create_tax_computation(case_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        current = tax_context(session, case)
        assessment = current.evaluate(current.declarations.get("regime"))
        result = assessment["computation"]
        if not result:
            raise HTTPException(409, detail={"message": "The selected computation is blocked.",
                                             "issues": assessment["issues"]})
        row = session.scalar(select(TaxComputationRow).where(TaxComputationRow.case_id == case.id,
                                                             TaxComputationRow.input_digest == current.key))
        if row is None:
            previous = latest_computation(session, case)
            row = TaxComputationRow(
                case_id=case.id, financial_snapshot_id=current.financial.id, declaration_id=current.declaration.id,
                version=previous.version + 1 if previous else 1, rules_version=TAX_RULESET, input_digest=current.key,
                record={"assessment_year": case.assessment_year, "target_form": case.target_form,
                        "declaration_version": current.declaration.version, "declarations": current.declaration.record,
                        "financial_snapshot_version": current.financial.version,
                        "financial_totals": current.financial_profile["totals"], "dated_payments": current.payments,
                        "statutory_sources": official_citations(result["rules"]),
                        "eligibility": assessment["candidate_forms"], "result": result, "issues": assessment["issues"]},
            )
            session.add(row)
            session.flush()
            audit(session, case, actor.id, "TAX_COMPUTATION_CREATED", version=row.version, status=result["status"])
        evaluate(session, case, actor.id, activate_tax=True)
        return computation_view(session, row, tax_context(session, case))


@app.get("/cases/{case_id}/tax/computations")
def list_tax_computations(case_id: UUID, request: Request, actor: Actor, limit: Limit = 25, offset: Offset = 0) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        current = tax_context(session, case)
        rows = select(TaxComputationRow).where(TaxComputationRow.case_id == case.id).order_by(TaxComputationRow.version.desc())
        return page_of(session, rows, lambda row: {
            "id": row.id, "version": row.version, "status": review_status(session, row, current)[0],
            "created_at": iso_time(row.created_at),
        }, limit, offset)


def tax_computation_for(session: Session, case: CaseRow, computation_id: UUID) -> TaxComputationRow:
    row = session.scalar(select(TaxComputationRow).where(TaxComputationRow.case_id == case.id,
                                                        TaxComputationRow.id == str(computation_id)))
    if row is None:
        raise HTTPException(404, "Computation not found.")
    return row


@app.get("/cases/{case_id}/tax/computations/{computation_id}")
def get_tax_computation(case_id: UUID, computation_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        return computation_view(session, tax_computation_for(session, case, computation_id), tax_context(session, case))


@app.post("/cases/{case_id}/tax/computations/{computation_id}/review", max_body_size=MAX_JSON_BYTES)
def review_tax_computation(case_id: UUID, computation_id: UUID, payload: ComputationReview,
                           request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        row = tax_computation_for(session, case, computation_id)
        current = tax_context(session, case)
        status, review = review_status(session, row, current)
        if status == "STALE":
            raise HTTPException(409, "A stale computation cannot be reviewed.")
        if review:
            if review.decision != payload.decision or review.reason != payload.reason:
                raise HTTPException(409, "A review decision is immutable. Update and recompute the inputs.")
            return computation_view(session, row, current)
        if payload.decision == "APPROVE" and status != "AWAITING_CA_REVIEW":
            raise HTTPException(409, "Only a complete current computation may be approved.")
        session.add(TaxReviewRow(computation_id=row.id, decision=payload.decision, reason=payload.reason, actor_id=actor.id))
        session.flush()
        audit(session, case, actor.id, "TAX_COMPUTATION_REVIEWED", version=row.version, decision=payload.decision)
        evaluate(session, case, actor.id, activate_tax=True)
        return computation_view(session, row, tax_context(session, case))


def return_draft_for(session: Session, case: CaseRow, draft_id: UUID) -> ReturnDraftRow:
    draft = session.scalar(select(ReturnDraftRow).where(ReturnDraftRow.case_id == case.id,
                                                       ReturnDraftRow.id == str(draft_id)))
    if draft is None:
        raise HTTPException(404, "Return draft not found.")
    return draft


@app.get("/cases/{case_id}/return/readiness", response_model=ReturnReadiness)
def get_return_readiness(case_id: UUID, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session:
        state, _ = return_readiness(session, case_for(session, case_id, actor))
        return state


@app.get("/cases/{case_id}/return/declarations")
def list_return_declarations(case_id: UUID, request: Request, actor: Actor, limit: Limit = 25, offset: Offset = 0) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        rows = select(ReturnDeclarationRow).where(ReturnDeclarationRow.case_id == case.id).order_by(
            ReturnDeclarationRow.version.desc())
        return page_of(session, rows, return_declaration_view, limit, offset)


@app.put("/cases/{case_id}/return/declarations", max_body_size=MAX_JSON_BYTES)
def save_return_declaration(case_id: UUID, payload: ReturnDeclarationWrite, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        data = payload.model_dump(mode="json", exclude={"expected_version"})
        try:
            row, changed = record_return_details(session, case, data, payload.expected_version, actor.id)
        except ReturnConflict as error:
            raise HTTPException(409, str(error)) from None
        if changed:
            audit(session, case, actor.id, "RETURN_DECLARATION_RECORDED", version=row.version)
            evaluate(session, case, actor.id, activate_return=True)
        return return_declaration_view(row)


@app.get("/cases/{case_id}/return/credit-events")
def list_return_credit_events(case_id: UUID, request: Request, actor: Actor,
                              limit: Limit = 50, offset: Offset = 0) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        current = return_context(session, case_for(session, case_id, actor))
        financial = current.tax.financial
        events = return_credit_events(session, financial.id) if financial else []
        return {"financial_version": financial.version if financial else None, "items": events[offset:offset+limit],
                "next_offset": offset + limit if len(events) > offset + limit else None}


@app.post("/cases/{case_id}/return/drafts", response_model=ReturnDraft, max_body_size=MAX_JSON_BYTES)
def create_return_draft(case_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        current = return_context(session, case)
        try:
            draft, changed = generate_return_draft(session, current)
        except ReturnConflict as error:
            raise HTTPException(409, str(error)) from None
        if changed:
            audit(session, case, actor.id, "RETURN_DRAFT_GENERATED", draft_id=draft.id, version=draft.version)
            evaluate(session, case, actor.id, activate_return=True)
            current = return_context(session, case)
        return return_draft_view(draft, return_draft_status(draft, current, return_review_events(session, draft)))


@app.get("/cases/{case_id}/return/drafts", response_model=DraftHistory)
def list_return_drafts(case_id: UUID, request: Request, actor: Actor, limit: Limit = 25, offset: Offset = 0) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        current = return_context(session, case)
        rows = select(ReturnDraftRow).where(ReturnDraftRow.case_id == case.id).order_by(ReturnDraftRow.version.desc())
        return page_of(session, rows, lambda draft: return_draft_summary(
            draft, return_draft_status(draft, current, return_review_events(session, draft))), limit, offset)


@app.get("/cases/{case_id}/return/drafts/{draft_id}", response_model=ReturnDraft)
def get_return_draft(case_id: UUID, draft_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        draft = return_draft_for(session, case, draft_id)
        state = return_draft_status(draft, return_context(session, case), return_review_events(session, draft))
        return return_draft_view(draft, state)


@app.get("/cases/{case_id}/return/drafts/{draft_id}/validation", response_model=ReturnValidationView)
def validate_return_draft(case_id: UUID, draft_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        draft = return_draft_for(session, case, draft_id)
        state = return_draft_status(draft, return_context(session, case), return_review_events(session, draft))
        return {**draft.record["validation"], "draft": return_draft_summary(draft, state)}


@app.get("/cases/{case_id}/return/drafts/{draft_id}/fields/{field_key}", response_model=ReturnFieldDetail)
def get_return_field(case_id: UUID, draft_id: UUID, field_key: str, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        draft = return_draft_for(session, case_for(session, case_id, actor), draft_id)
        field = draft.record["fields"].get(field_key)
        if field is None:
            raise HTTPException(404, "Return field not found.")
        evidence = draft.record["evidence_groups"]
        return {**private_field_view(field),
                "evidence": {key: evidence.get(key, []) for key in field["provenance"]["evidence_groups"]}}


@app.get("/cases/{case_id}/return/drafts/{draft_id}/evidence")
def get_return_evidence(case_id: UUID, draft_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        draft = return_draft_for(session, case, draft_id)
        return {"draft_id": draft.id, "items": return_evidence_status(session, case.id, case.assessment_year, draft.record)}


@app.get("/cases/{case_id}/return/drafts/{draft_id}/reviews")
def list_return_reviews(case_id: UUID, draft_id: UUID, request: Request, actor: Actor,
                        limit: Limit = 25, offset: Offset = 0) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        draft = return_draft_for(session, case_for(session, case_id, actor), draft_id)
        rows = select(ReturnReviewRow).where(ReturnReviewRow.draft_id == draft.id).order_by(ReturnReviewRow.version)
        return page_of(session, rows, return_event_view, limit, offset)


@app.post("/cases/{case_id}/return/drafts/{draft_id}/reviews", response_model=ReturnDraft, max_body_size=MAX_JSON_BYTES)
def save_return_review(case_id: UUID, draft_id: UUID, payload: DraftDecision, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        draft = return_draft_for(session, case, draft_id)
        current = return_context(session, case)
        data = payload.model_dump(exclude={"expected_review_version", "action"})
        try:
            event, changed = review_return_draft(session, draft, current, payload.action, data,
                                                 payload.expected_review_version, actor.id)
        except ReturnConflict as error:
            raise HTTPException(409, str(error)) from None
        if changed:
            audit(session, case, actor.id, "RETURN_CA_DECISION", draft_id=draft.id, event_id=event.id,
                  action=event.action, review_version=event.version)
            evaluate(session, case, actor.id, activate_return=True)
            current = return_context(session, case)
        return return_draft_view(draft, return_draft_status(draft, current, return_review_events(session, draft)))


def return_artifact(session: Session, case_id: UUID, draft_id: UUID, actor: Principal) -> tuple[ReturnDraftRow, dict]:
    case = case_for(session, case_id, actor)
    draft = return_draft_for(session, case, draft_id)
    state = return_draft_status(draft, return_context(session, case), return_review_events(session, draft))
    if actor.role != "CA" and state["finalization"] is None:
        raise HTTPException(403, "The assigned CA must finalize the draft before sharing its report.")
    return draft, state


def return_download_headers(draft: ReturnDraftRow, state: dict, extension: str) -> dict:
    suffix = "-superseded" if state["stale"] else ""
    filename = f"velora-{draft.record['form']}-{draft.record['assessment_year']}-v{draft.version}{suffix}.{extension}"
    return {"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff", "X-Velora-Draft-Stale": str(state["stale"]).lower()}


@app.get("/cases/{case_id}/return/drafts/{draft_id}/summary", response_class=PlainTextResponse)
def get_return_summary(case_id: UUID, draft_id: UUID, request: Request, actor: Actor) -> PlainTextResponse:
    with Session(request.app.state.engine) as session:
        draft, state = return_artifact(session, case_id, draft_id, actor)
        headers = return_download_headers(draft, state, "txt")
        headers.pop("Content-Disposition")
        return PlainTextResponse(return_summary_text(draft.record, state, draft.version), headers=headers)


@app.get("/cases/{case_id}/return/drafts/{draft_id}/report", response_class=Response,
         responses={200: {"content": {"application/pdf": {}}}})
def download_return_report(case_id: UUID, draft_id: UUID, request: Request, actor: Actor,
                           archive: bool = False) -> Response:
    with Session(request.app.state.engine) as session:
        draft, state = return_artifact(session, case_id, draft_id, actor)
        released = (state["finalization"] or {}).get("release_evidence")
        if archive:
            require_ca(actor)
            if released is None:
                raise HTTPException(409, "This release has no captured report evidence. Download the current status report.")
            render_state = state | {"stale": False, "report_evidence": released}
        else:
            evidence = return_evidence_status(session, draft.case_id, draft.record["assessment_year"], draft.record)
            stale = state["stale"] or any(item["status"] != "CA_VERIFIED" for item in evidence)
            state = state | {"stale": stale}
            render_state = state | {"report_evidence": released if not stale and released is not None else evidence}
        return Response(content=render_return_pdf(draft.record, render_state, draft.version), media_type="application/pdf",
                        headers=return_download_headers(draft, state, "pdf"))


@app.get("/cases/{case_id}/return/drafts/{draft_id}/export-capabilities", response_model=ReturnExportCapabilities)
def get_return_export_capabilities(case_id: UUID, draft_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        draft = return_draft_for(session, case, draft_id)
        evaluation = official_export.evaluate(session, case, draft)
        return return_export_capability(draft.record, draft.record["validation"]["schema"], evaluation)


def official_download_headers(row: OfficialExportRow) -> dict:
    synthetic = row.provenance["software_registration"]["environment"] != "PRODUCTION"
    suffix = "-SYNTHETIC-TEST-ONLY" if synthetic else ""
    filename = f"{row.form}-AY2026-27-v{row.version}{suffix}.json"
    return {"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff", "X-Velora-Export-Sha256": row.sha256,
            "X-Velora-Synthetic-Metadata": str(synthetic).lower(), "X-Velora-Government-Filing": "unsupported"}


def official_refusal(session: Session, case: CaseRow, actor: Principal, draft: ReturnDraftRow,
                     error: official_export.ExportRefused, event: str) -> JSONResponse:
    evaluation = official_export.public(error.evaluation)
    audit(session, case, actor.id, event, draft_id=draft.id, blockers=evaluation["blockers"])
    return JSONResponse({"detail": {"message": str(error), "blockers": evaluation["blockers"],
                                    "warnings": evaluation["warnings"],
                                    "levels": evaluation["levels"], "gates": evaluation["gates"],
                                    "official_itr_json": False}}, status_code=409)


@app.get("/cases/{case_id}/return/drafts/{draft_id}/export")
def export_return(case_id: UUID, draft_id: UUID, request: Request, actor: Actor,
                  format: Literal["internal", "summary", "official"] = "internal") -> Response:
    if format == "official":
        return export_official_format(case_id, draft_id, request, actor)
    with Session(request.app.state.engine) as session:
        draft, state = return_artifact(session, case_id, draft_id, actor)
        if format == "summary":
            return PlainTextResponse(return_summary_text(draft.record, state, draft.version),
                                     headers=return_download_headers(draft, state, "txt"))
        require_ca(actor)
        data = {"format": "VELORA_INTERNAL_RETURN", "filing_ready": False, "draft": return_draft_view(draft, state)}
        return JSONResponse(data, headers=return_download_headers(draft, state, "json"))


def export_official_format(case_id: UUID, draft_id: UUID, request: Request, actor: Principal) -> Response:
    """Serve the newest current official snapshot, or explain with HTTP 409 why none is available."""
    with Session(request.app.state.engine) as session, session.begin():
        draft, _ = return_artifact(session, case_id, draft_id, actor)
        require_ca(actor)
        case = case_for(session, case_id, actor, write=True)
        rows = session.scalars(select(OfficialExportRow).where(OfficialExportRow.draft_id == draft.id)
                               .order_by(OfficialExportRow.version.desc())).all()
        for row in rows:
            if official_export.verify(session, case, row)["current"]:
                audit(session, case, actor.id, "OFFICIAL_EXPORT_DOWNLOADED", draft_id=draft.id, export_id=row.id,
                      sha256=row.sha256)
                return Response(row.content, media_type="application/json", headers=official_download_headers(row))
        evaluation = official_export.evaluate(session, case, draft)
        detail = return_export_capability(draft.record, draft.record["validation"]["schema"], evaluation)
        if detail["official_itr_json"]:
            detail |= {"official_itr_json": False, "official_blockers": ["OFFICIAL_EXPORT_NOT_CREATED"]}
        return JSONResponse({"detail": detail}, status_code=409)


@app.get("/cases/{case_id}/return/drafts/{draft_id}/official")
def get_official_evaluation(case_id: UUID, draft_id: UUID, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        draft = return_draft_for(session, case, draft_id)
        return official_export.public(official_export.evaluate(session, case, draft))


@app.get("/cases/{case_id}/return/drafts/{draft_id}/official/candidate")
def download_official_candidate(case_id: UUID, draft_id: UUID, request: Request, actor: Actor) -> Response:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        draft = return_draft_for(session, case, draft_id)
        try:
            content, evaluation = official_export.candidate(session, case, draft)
        except official_export.ExportRefused as error:
            return official_refusal(session, case, actor, draft, error, "OFFICIAL_CANDIDATE_REFUSED")
        digest = sha256(content.encode()).hexdigest()
        audit(session, case, actor.id, "OFFICIAL_CANDIDATE_DOWNLOADED", draft_id=draft.id, sha256=digest)
        filename = f"{draft.record['form']}-AY2026-27-v{draft.version}-utility-verification-candidate-NOT-FOR-FILING.json"
        return Response(content, media_type="application/json", headers={
            "Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff", "X-Velora-Export-Sha256": digest,
            "X-Velora-Official-Export": "false", "X-Velora-Government-Filing": "unsupported"})


@app.get("/cases/{case_id}/return/drafts/{draft_id}/official/taxpayer-confirmation")
def get_taxpayer_confirmation(case_id: UUID, draft_id: UUID, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session:
        draft, _ = return_artifact(session, case_id, draft_id, actor)
        case = case_for(session, case_id, actor)
        return official_export.statement_view(official_export.evaluate(session, case, draft))


@app.post("/cases/{case_id}/return/drafts/{draft_id}/official/taxpayer-confirmation", max_body_size=MAX_JSON_BYTES)
def confirm_official_representation(case_id: UUID, draft_id: UUID, payload: TaxpayerConfirmation,
                                    request: Request, actor: Actor) -> dict:
    if actor.role != "CLIENT":
        raise HTTPException(403, "Only the assigned taxpayer can confirm the official representation.")
    if not payload.accepted:
        raise HTTPException(422, "Accept the statement to record a confirmation.")
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        draft = return_draft_for(session, case, draft_id)
        try:
            row, changed = official_export.confirm(session, case, draft, actor.id, payload.draft_version,
                                                   payload.body_sha256)
        except official_export.ExportRefused as error:
            return official_refusal(session, case, actor, draft, error, "OFFICIAL_CONFIRMATION_REFUSED")
        if changed:
            audit(session, case, actor.id, "OFFICIAL_TAXPAYER_CONFIRMATION_RECORDED", draft_id=draft.id,
                  confirmation_id=row.id, body_sha256=row.body_sha256)
        return official_export.statement_view(official_export.evaluate(session, case, draft))


@app.post("/cases/{case_id}/return/drafts/{draft_id}/official/exports", max_body_size=MAX_JSON_BYTES)
def create_official_export(case_id: UUID, draft_id: UUID, payload: OfficialExportRequest,
                           request: Request, actor: Actor) -> Response:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        draft = return_draft_for(session, case, draft_id)
        try:
            row, changed, _ = official_export.create(session, case, draft, actor.id, payload.intermediary_city,
                                                     acknowledged=payload.acknowledged_warnings)
        except official_export.ExportRefused as error:
            return official_refusal(session, case, actor, draft, error, "OFFICIAL_EXPORT_REFUSED")
        if changed:
            audit(session, case, actor.id, "OFFICIAL_EXPORT_CREATED", draft_id=draft.id, export_id=row.id,
                  version=row.version, sha256=row.sha256, scenario=row.scenario, reason=payload.reason,
                  acknowledged_warnings=sorted(payload.acknowledged_warnings))
        return JSONResponse(official_export.export_view(row), status_code=201 if changed else 200)


@app.get("/cases/{case_id}/return/drafts/{draft_id}/official/exports")
def list_official_exports(case_id: UUID, draft_id: UUID, request: Request, actor: Actor,
                          limit: Limit = 25, offset: Offset = 0) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        draft = return_draft_for(session, case, draft_id)
        rows = select(OfficialExportRow).where(OfficialExportRow.draft_id == draft.id).order_by(
            OfficialExportRow.version.desc())
        return page_of(session, rows, lambda row: official_export.export_view(
            row, official_export.verify(session, case, row)), limit, offset)


@app.get("/cases/{case_id}/return/drafts/{draft_id}/official/exports/{export_id}")
def download_official_export(case_id: UUID, draft_id: UUID, export_id: UUID, request: Request, actor: Actor) -> Response:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor, write=True)
        draft = return_draft_for(session, case, draft_id)
        row = session.scalar(select(OfficialExportRow).where(OfficialExportRow.id == str(export_id),
                                                             OfficialExportRow.draft_id == draft.id))
        if row is None:
            raise HTTPException(404, "Official export not found.")
        verification = official_export.verify(session, case, row)
        if not verification["current"]:
            audit(session, case, actor.id, "OFFICIAL_EXPORT_DOWNLOAD_REFUSED", draft_id=draft.id, export_id=row.id,
                  blockers=verification["blockers"], checks=verification["checks"])
            return JSONResponse({"detail": {"message": "This official export is superseded or no longer passes its gates.",
                                            **official_export.export_view(row, verification)}}, status_code=409)
        audit(session, case, actor.id, "OFFICIAL_EXPORT_DOWNLOADED", draft_id=draft.id, export_id=row.id, sha256=row.sha256)
        return Response(row.content, media_type="application/json", headers=official_download_headers(row))


def knowledge_scope(case: CaseRow, actor: Principal) -> Scope:
    return Scope(case.id, case.ca_id, case.assessment_year, actor.id, actor.role)


def require_knowledge(request: Request) -> Knowledge:
    knowledge = request.app.state.knowledge
    if knowledge is None:
        raise HTTPException(503, "Enable the local PostgreSQL and pgvector knowledge service.")
    return knowledge


@app.post("/cases/{case_id}/knowledge/index", max_body_size=MAX_JSON_BYTES)
def index_knowledge(case_id: UUID, payload: KnowledgeIndex, request: Request, actor: Actor) -> dict:
    require_ca(actor)
    with Session(request.app.state.engine) as session, session.begin():
        case = case_for(session, case_id, actor)
        if payload.document_id is not None:
            document_for(session, case, payload.document_id)
        knowledge = require_knowledge(request)
        try:
            result = knowledge.index_case(session, knowledge_scope(case, actor),
                                          str(payload.document_id) if payload.document_id else None)
        except KnowledgeLimit as error:
            raise HTTPException(413, str(error)) from None
        except LocalModelError as error:
            raise HTTPException(503, str(error)) from None
        if result["embedded"] or result["removed"]:
            audit(session, case, actor.id, "KNOWLEDGE_INDEX_UPDATED", **result)
        return result


@app.post("/cases/{case_id}/knowledge/search", max_body_size=MAX_JSON_BYTES)
def search_knowledge(case_id: UUID, payload: KnowledgeSearch, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        if payload.space == "CASE":
            require_ca(actor)
        knowledge = require_knowledge(request)
        try:
            results = knowledge.search(session, knowledge_scope(case, actor), payload.query, payload.space, payload.k,
                                       kind=payload.kind, document_id=str(payload.document_id) if payload.document_id else None,
                                       strategy=payload.strategy)
        except LocalModelError as error:
            raise HTTPException(503, str(error)) from None
        return {"space": payload.space, "results": results, "embedding": knowledge.configuration,
                "strategy": payload.strategy}


@app.post("/cases/{case_id}/assistant/query", response_model=AssistantReply, max_body_size=MAX_JSON_BYTES)
def query_assistant(case_id: UUID, payload: AssistantQuery, request: Request, actor: Actor) -> dict:
    with Session(request.app.state.engine) as session:
        case = case_for(session, case_id, actor)
        try:
            return answer(session, case, knowledge_scope(case, actor), payload.question, payload.space,
                          request.app.state.knowledge)
        except LocalModelError:
            raise HTTPException(503, "The local assistant model is temporarily unavailable.") from None

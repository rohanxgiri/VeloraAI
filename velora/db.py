"""Relational persistence for the local synthetic-data API."""

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint, create_engine, event
from sqlalchemy.engine import Engine, URL
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_time(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:  # SQLite returns the UTC timestamp without an offset.
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


WORKSPACE_CLIENT_PREFIX = "workspace-"


class WorkspaceClientRow(Base):
    __tablename__ = "workspace_clients"

    ca_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CaseRow(Base):
    __tablename__ = "cases"
    __table_args__ = (UniqueConstraint("ca_id", "client_id", "assessment_year", "target_form"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    client_id: Mapped[str] = mapped_column(String(48))
    ca_id: Mapped[str] = mapped_column(String(48))
    assessment_year: Mapped[str] = mapped_column(String(7))
    target_form: Mapped[str] = mapped_column(String(5))
    facts: Mapped[dict] = mapped_column(JSON)
    profile_revision: Mapped[int] = mapped_column(default=1)
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class DocumentRow(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("case_id", "sha256"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    sha256: Mapped[str] = mapped_column(String(64))
    original_name: Mapped[str] = mapped_column(String(255))
    size: Mapped[int]
    stored: Mapped[bool]
    processing: Mapped[dict] = mapped_column(JSON)
    pages: Mapped[list] = mapped_column(JSON, deferred=True)
    signals: Mapped[list] = mapped_column(JSON, deferred=True)
    kind: Mapped[str] = mapped_column(String(50))
    assessment_year: Mapped[str | None] = mapped_column(String(7))
    status: Mapped[str] = mapped_column(String(20))
    revision: Mapped[int] = mapped_column(default=1)
    review: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class NotificationRow(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("case_id", "code", "subject", "recipient_role"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))
    subject: Mapped[str] = mapped_column(String(48))
    recipient_role: Mapped[str] = mapped_column(String(6))
    recipient_id: Mapped[str] = mapped_column(String(48))
    message: Mapped[str] = mapped_column(String(500))
    context: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditRow(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    actor_id: Mapped[str]
    event: Mapped[str]
    details: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


def open_database(database_url: str | None, data_dir: Path) -> Engine:
    url = database_url or URL.create("sqlite", database=str(data_dir / "velora.sqlite3"))
    options = {"connect_args": {"timeout": 10}} if not database_url else {
        "pool_pre_ping": True, "connect_args": {"connect_timeout": 5}
    }
    engine = create_engine(url, hide_parameters=True, **options)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys = ON")
    return engine

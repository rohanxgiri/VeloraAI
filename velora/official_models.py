"""Append-only taxpayer confirmations and official ITR JSON export snapshots."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, new_id, utc_now


class OfficialConfirmationRow(Base):
    """The assigned client's confirmation of one finalized draft's official representation."""

    __tablename__ = "official_export_confirmations"
    __table_args__ = (UniqueConstraint("draft_id", "body_sha256", "actor_id", "statement_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    draft_id: Mapped[str] = mapped_column(ForeignKey("return_drafts.id"), index=True)
    draft_version: Mapped[int]
    body_sha256: Mapped[str] = mapped_column(String(64))
    statement_version: Mapped[str] = mapped_column(String(32))
    actor_id: Mapped[str] = mapped_column(String(48))
    record: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class OfficialExportRow(Base):
    """An immutable official JSON file with the provenance needed to re-derive and verify it."""

    __tablename__ = "official_exports"
    __table_args__ = (UniqueConstraint("case_id", "version"), UniqueConstraint("draft_id", "sha256"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    draft_id: Mapped[str] = mapped_column(ForeignKey("return_drafts.id"), index=True)
    draft_version: Mapped[int]
    version: Mapped[int]
    form: Mapped[str] = mapped_column(String(8))
    scenario: Mapped[str] = mapped_column(String(32))
    engine_version: Mapped[str] = mapped_column(String(64))
    sha256: Mapped[str] = mapped_column(String(64))
    body_sha256: Mapped[str] = mapped_column(String(64))
    content: Mapped[str] = mapped_column(Text)
    provenance: Mapped[dict] = mapped_column(JSON)
    actor_id: Mapped[str] = mapped_column(String(48))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


OFFICIAL_TABLES = (OfficialConfirmationRow.__table__, OfficialExportRow.__table__)

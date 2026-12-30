"""Append only return inputs, drafts and CA lifecycle events."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, new_id, utc_now


class ReturnDeclarationRow(Base):
    __tablename__ = "return_declarations"
    __table_args__ = (UniqueConstraint("case_id", "version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    version: Mapped[int]
    digest: Mapped[str] = mapped_column(String(64))
    actor_id: Mapped[str] = mapped_column(String(48))
    record: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ReturnDraftRow(Base):
    __tablename__ = "return_drafts"
    __table_args__ = (UniqueConstraint("case_id", "version"), UniqueConstraint("case_id", "input_digest"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    computation_id: Mapped[str] = mapped_column(ForeignKey("tax_computations.id"))
    declaration_id: Mapped[str | None] = mapped_column(ForeignKey("return_declarations.id"))
    version: Mapped[int]
    mapping_version: Mapped[str] = mapped_column(String(64))
    input_digest: Mapped[str] = mapped_column(String(64))
    record: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ReturnReviewRow(Base):
    __tablename__ = "return_review_events"
    __table_args__ = (UniqueConstraint("draft_id", "version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    draft_id: Mapped[str] = mapped_column(ForeignKey("return_drafts.id"), index=True)
    version: Mapped[int]
    actor_id: Mapped[str] = mapped_column(String(48))
    action: Mapped[str] = mapped_column(String(24))
    record: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


RETURN_TABLES = (ReturnDeclarationRow.__table__, ReturnDraftRow.__table__, ReturnReviewRow.__table__)

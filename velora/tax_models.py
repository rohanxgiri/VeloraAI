"""Append only statutory declarations, computation snapshots and review decisions."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, new_id, utc_now


class TaxDeclarationRow(Base):
    __tablename__ = "tax_declarations"
    __table_args__ = (UniqueConstraint("case_id", "version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    version: Mapped[int]
    digest: Mapped[str] = mapped_column(String(64))
    actor_id: Mapped[str] = mapped_column(String(48))
    record: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class TaxComputationRow(Base):
    __tablename__ = "tax_computations"
    __table_args__ = (UniqueConstraint("case_id", "version"), UniqueConstraint("case_id", "input_digest"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    financial_snapshot_id: Mapped[str] = mapped_column(ForeignKey("financial_snapshots.id"))
    declaration_id: Mapped[str] = mapped_column(ForeignKey("tax_declarations.id"))
    version: Mapped[int]
    rules_version: Mapped[str] = mapped_column(String(64))
    input_digest: Mapped[str] = mapped_column(String(64))
    record: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class TaxReviewRow(Base):
    __tablename__ = "tax_computation_reviews"

    computation_id: Mapped[str] = mapped_column(ForeignKey("tax_computations.id"), primary_key=True)
    decision: Mapped[str] = mapped_column(String(10))
    actor_id: Mapped[str] = mapped_column(String(48))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


TAX_TABLES = (TaxDeclarationRow.__table__, TaxComputationRow.__table__, TaxReviewRow.__table__)

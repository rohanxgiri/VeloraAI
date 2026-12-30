"""Versioned reconciliation records. Monetary columns contain INR paise."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, new_id, utc_now


class FinancialSnapshotRow(Base):
    __tablename__ = "financial_snapshots"
    __table_args__ = (UniqueConstraint("case_id", "version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    version: Mapped[int]
    rules: Mapped[str] = mapped_column(String(64))
    digest: Mapped[str] = mapped_column(String(64))
    profile: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class FinancialSourceRow(Base):
    __tablename__ = "financial_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    snapshot_id: Mapped[str] = mapped_column(ForeignKey("financial_snapshots.id"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"))
    document_revision: Mapped[int]
    checksum: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(50))


class FinancialObservationRow(Base):
    __tablename__ = "financial_observations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    snapshot_id: Mapped[str] = mapped_column(ForeignKey("financial_snapshots.id"), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("financial_sources.id"))
    category: Mapped[str] = mapped_column(String(32))
    field: Mapped[str] = mapped_column(String(64))
    amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    attributes: Mapped[dict] = mapped_column(JSON)
    evidence: Mapped[list] = mapped_column(JSON)


class ReconciliationGroupRow(Base):
    __tablename__ = "reconciliation_groups"
    __table_args__ = (UniqueConstraint("snapshot_id", "key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    snapshot_id: Mapped[str] = mapped_column(ForeignKey("financial_snapshots.id"), index=True)
    key: Mapped[str] = mapped_column(String(32))
    category: Mapped[str] = mapped_column(String(32))
    identity: Mapped[dict] = mapped_column(JSON)
    observation_ids: Mapped[list] = mapped_column(JSON)


class ConsolidatedFactRow(Base):
    __tablename__ = "consolidated_facts"
    __table_args__ = (UniqueConstraint("group_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    snapshot_id: Mapped[str] = mapped_column(ForeignKey("financial_snapshots.id"), index=True)
    group_id: Mapped[str] = mapped_column(ForeignKey("reconciliation_groups.id"))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    method: Mapped[str] = mapped_column(String(32))
    provenance: Mapped[list] = mapped_column(JSON)


class ReconciliationConflictRow(Base):
    __tablename__ = "reconciliation_conflicts"
    __table_args__ = (UniqueConstraint("snapshot_id", "key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    snapshot_id: Mapped[str] = mapped_column(ForeignKey("financial_snapshots.id"), index=True)
    key: Mapped[str] = mapped_column(String(32))
    signature: Mapped[str] = mapped_column(String(64))
    code: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(500))
    assigned_ca: Mapped[str] = mapped_column(String(48))
    observation_ids: Mapped[list] = mapped_column(JSON)


class CaResolutionRow(Base):
    __tablename__ = "reconciliation_resolutions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    conflict_id: Mapped[str] = mapped_column(ForeignKey("reconciliation_conflicts.id"))
    conflict_key: Mapped[str] = mapped_column(String(32))
    signature: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(24))
    observation_id: Mapped[str] = mapped_column(ForeignKey("financial_observations.id"))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(String(500))
    actor_id: Mapped[str] = mapped_column(String(48))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


FINANCIAL_TABLES = (
    FinancialSnapshotRow.__table__, FinancialSourceRow.__table__, FinancialObservationRow.__table__,
    ReconciliationGroupRow.__table__, ConsolidatedFactRow.__table__, ReconciliationConflictRow.__table__,
    CaResolutionRow.__table__,
)

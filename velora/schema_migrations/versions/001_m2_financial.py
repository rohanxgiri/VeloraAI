"""Add immutable financial snapshots and CA decisions to the M1 database."""

from alembic import op

from velora.financial_models import FINANCIAL_TABLES

revision = "001_m2_financial"
down_revision = None


def upgrade():
    connection = op.get_bind()
    for table in FINANCIAL_TABLES:
        table.create(connection)

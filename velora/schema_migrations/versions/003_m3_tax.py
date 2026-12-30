"""Add declarations, deterministic computations and review records."""

from alembic import op

from velora.tax_models import TAX_TABLES

revision = "003_m3_tax"
down_revision = "001_m2_financial"


def upgrade():
    for table in TAX_TABLES:
        table.create(op.get_bind())


def downgrade():
    for table in reversed(TAX_TABLES):
        table.drop(op.get_bind())

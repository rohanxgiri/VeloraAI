"""Add internal return drafts and immutable review history."""

from alembic import op

from velora.return_models import RETURN_TABLES

revision = "004_m4_return"
down_revision = "003_m3_tax"


def upgrade():
    for table in RETURN_TABLES:
        table.create(op.get_bind())


def downgrade():
    for table in reversed(RETURN_TABLES):
        table.drop(op.get_bind())

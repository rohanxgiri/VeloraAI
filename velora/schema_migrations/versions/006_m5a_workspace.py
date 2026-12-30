"""Add CA-owned directory records without changing existing case access."""

from alembic import op

from velora.db import WorkspaceClientRow

revision = "006_m5a_workspace"
down_revision = "005_m4c_append_only"


def upgrade():
    WorkspaceClientRow.__table__.create(op.get_bind())


def downgrade():
    WorkspaceClientRow.__table__.drop(op.get_bind())

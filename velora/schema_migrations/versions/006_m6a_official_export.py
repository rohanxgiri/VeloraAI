"""Add append-only official export confirmations and snapshots."""

from alembic import op

from velora.official_models import OFFICIAL_TABLES

revision = "006_m6a_official_export"
down_revision = "005_m4c_append_only"

TABLES = tuple(table.name for table in OFFICIAL_TABLES)
TRIGGER = "velora_append_only"


def upgrade():
    conn = op.get_bind()
    for table in OFFICIAL_TABLES:
        table.create(conn)
    if conn.dialect.name == "postgresql":
        schema = op.get_context().opts["version_table_schema"]
        namespace = conn.dialect.identifier_preparer.quote_schema(schema)
        for table in TABLES:
            # Reuses the guard function created by 005_m4c_append_only in the same schema.
            op.execute(f"CREATE TRIGGER {TRIGGER} BEFORE UPDATE OR DELETE ON {namespace}.{table} "
                       f"FOR EACH ROW EXECUTE FUNCTION {namespace}.velora_guard_history()")
        return
    for table in TABLES:
        for operation in ("UPDATE", "DELETE"):
            op.execute(f"CREATE TRIGGER {table}_{TRIGGER}_{operation.lower()} BEFORE {operation} ON {table} "
                       f"BEGIN SELECT RAISE(ABORT, 'Velora history is append-only'); END")


def downgrade():
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        schema = op.get_context().opts["version_table_schema"]
        namespace = conn.dialect.identifier_preparer.quote_schema(schema)
        for table in TABLES:
            op.execute(f"DROP TRIGGER {TRIGGER} ON {namespace}.{table}")
    else:
        for table in TABLES:
            for operation in ("update", "delete"):
                op.execute(f"DROP TRIGGER {table}_{TRIGGER}_{operation}")
    for table in reversed(OFFICIAL_TABLES):
        table.drop(conn)

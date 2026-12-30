"""Enforce append-only history for finalized snapshot rows."""

from alembic import op

revision = "005_m4c_append_only"
down_revision = "004_m4_return"

TABLES = (
    "financial_snapshots", "financial_sources", "financial_observations", "reconciliation_groups",
    "consolidated_facts", "reconciliation_conflicts", "reconciliation_resolutions",
    "tax_declarations", "tax_computations", "tax_computation_reviews",
    "return_declarations", "return_drafts", "return_review_events",
)
TRIGGER = "velora_append_only"


def upgrade():
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        schema = op.get_context().opts["version_table_schema"]
        namespace = conn.dialect.identifier_preparer.quote_schema(schema)
        op.execute(f"""
            CREATE FUNCTION {namespace}.velora_guard_history() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
              IF TG_TABLE_NAME = 'financial_snapshots' AND TG_OP = 'UPDATE' THEN
                IF OLD.profile::jsonb = '{{}}'::jsonb AND NEW.profile::jsonb <> '{{}}'::jsonb
                   AND (to_jsonb(NEW) - 'profile') = (to_jsonb(OLD) - 'profile') THEN
                  RETURN NEW;
                END IF;
              END IF;
              RAISE EXCEPTION 'Velora history is append-only' USING ERRCODE = '23514';
            END;
            $$
        """)
        for table in TABLES:
            op.execute(f"CREATE TRIGGER {TRIGGER} BEFORE UPDATE OR DELETE ON {namespace}.{table} "
                       f"FOR EACH ROW EXECUTE FUNCTION {namespace}.velora_guard_history()")
        return
    for table in TABLES:
        for operation in ("UPDATE", "DELETE"):
            guard = ""
            if operation == "UPDATE" and table == "financial_snapshots":
                guard = ("WHEN NOT (OLD.profile = '{}' AND NEW.profile <> '{}' "
                         "AND NEW.id = OLD.id AND NEW.case_id = OLD.case_id AND NEW.version = OLD.version "
                         "AND NEW.rules = OLD.rules AND NEW.digest = OLD.digest AND NEW.created_at = OLD.created_at)")
            op.execute(f"CREATE TRIGGER {table}_{TRIGGER}_{operation.lower()} BEFORE {operation} ON {table} "
                       f"{guard} BEGIN SELECT RAISE(ABORT, 'Velora history is append-only'); END")


def downgrade():
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        schema = op.get_context().opts["version_table_schema"]
        namespace = conn.dialect.identifier_preparer.quote_schema(schema)
        for table in TABLES:
            op.execute(f"DROP TRIGGER {TRIGGER} ON {namespace}.{table}")
        op.execute(f"DROP FUNCTION {namespace}.velora_guard_history()")
        return
    for table in TABLES:
        for operation in ("update", "delete"):
            op.execute(f"DROP TRIGGER {table}_{TRIGGER}_{operation}")

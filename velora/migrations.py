"""Apply additive schema revisions to a configured local development database."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from .db import AuditRow, Base, CaseRow, DocumentRow, NotificationRow

M1_TABLES = (CaseRow.__table__, DocumentRow.__table__, NotificationRow.__table__, AuditRow.__table__)


def migrate(engine: Engine, *, vector: bool = False) -> None:
    if vector and engine.dialect.name != "postgresql":
        raise RuntimeError("Vector search requires PostgreSQL with pgvector. SQLite supports the deterministic workflow.")
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).with_name("schema_migrations")))
    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(8602731)"))
            schema = connection.scalar(text("SELECT current_schema()"))
            if schema is None:
                raise RuntimeError("Select a writable PostgreSQL schema for Velora.")
            inspector = inspect(connection)
            for table in M1_TABLES:
                if not inspector.has_table(table.name, schema=schema):
                    table.create(connection)
            config.attributes["version_table_schema"] = schema
        else:
            connection.execute(text("BEGIN IMMEDIATE"))
            Base.metadata.create_all(connection, tables=M1_TABLES)
        config.attributes["connection"] = connection
        command.upgrade(config, "006_m6a_official_export")
        if vector:
            command.upgrade(config, "002_m2_knowledge")

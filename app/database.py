"""Shared storage and migration entry point for web and scheduled jobs."""
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Column, Integer, JSON, LargeBinary, MetaData, String, Table, create_engine
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
url = make_url(os.getenv("DATABASE_URL", "sqlite:///" + (ROOT / "monitor.db").as_posix()))
if url.drivername in ("postgres", "postgresql"):
    url = url.set(drivername="postgresql+psycopg")
engine = create_engine(url, pool_pre_ping=True)
metadata = MetaData()
runs = Table("runs", metadata, Column("id", Integer, primary_key=True),
             Column("snapshot", JSON, nullable=False), Column("xlsx", LargeBinary, nullable=False))
days = Table("pilot_days", metadata,
             Column("day", String(10), primary_key=True),
             Column("tick", Integer, nullable=False),
             Column("attempts", JSON, nullable=False),
             Column("run_id", Integer),
             Column("delivery", String(30), nullable=False),
             Column("sends", Integer, nullable=False))


def migrate(target):
    config = Config(str(ROOT / "alembic.ini"))
    with target.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")

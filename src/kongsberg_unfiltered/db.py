"""Engine creation and schema management."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event, make_url
from sqlalchemy.pool import StaticPool

from kongsberg_unfiltered.models import Base


def create_db_engine(url: str) -> Engine:
    """Create an engine. `sqlite://` (in-memory) shares one connection so all sessions see it."""
    kwargs: dict[str, Any] = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in {"sqlite://", "sqlite:///:memory:"}:
            kwargs["poolclass"] = StaticPool
        else:
            database = make_url(url).database
            if database:
                Path(database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, **kwargs)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection: Any, _record: Any) -> None:  # pyright: ignore[reportUnusedFunction]
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def create_schema(engine: Engine) -> None:
    """Create all tables directly from the models. For tests; real databases use `upgrade`."""
    Base.metadata.create_all(engine)


def alembic_config(url: str) -> Config:
    config = Config()
    config.set_main_option(
        "script_location", str(files("kongsberg_unfiltered").joinpath("migrations"))
    )
    config.set_main_option("sqlalchemy.url", url)
    return config


def upgrade(url: str) -> None:
    """Apply all migrations to the database at `url`."""
    create_db_engine(url).dispose()  # ensures the parent directory exists
    command.upgrade(alembic_config(url), "head")

"""The database connection. Every query runs in a transaction that says who is asking."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from uuid import UUID

from sqlalchemy import Connection, Engine, create_engine, text

from app.core.config import settings


@lru_cache
def get_engine() -> Engine:
    # Created on first use, so the apps still start while DATABASE_URL is blank.
    # Supabase's session pooler allows few connections, so requests share a small pool.
    return create_engine(
        settings.database_url.get_secret_value(), pool_pre_ping=True, pool_size=5, max_overflow=3
    )


def begin():
    """One transaction as repdesk_api. Tests replace this with one they roll back."""
    return get_engine().begin()


def set_identity(conn: Connection, user_id: UUID, gym_id: UUID | None) -> None:
    """Lasts until the transaction ends. The database looks up the user's role itself."""
    conn.execute(
        text("select set_config('app.user_id', :user, true), set_config('app.gym_id', :gym, true)"),
        {"user": str(user_id), "gym": str(gym_id or "")},
    )


@contextmanager
def transaction(user_id: UUID, gym_id: UUID | None = None) -> Iterator[Connection]:
    """Both ids must come from the verified session, never from the request body."""
    with begin() as conn:
        set_identity(conn, user_id, gym_id)
        yield conn

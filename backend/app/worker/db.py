"""The worker's own database connection. Its role serves every gym but can only do its jobs."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine

from app.core.config import settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        settings.worker_database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=1,
        max_overflow=1,
    )


def begin():
    """One transaction as repdesk_worker. Tests replace this with one they roll back."""
    return get_engine().begin()

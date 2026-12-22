"""These tests connect as repdesk_api, use the seeded demo gyms and roll back every change."""

import hashlib
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import settings
from app.core.db import get_engine, set_identity

GYM_A = "Iron House"
GYM_B = "Lahore Fitness"


def seed_id(name: str) -> UUID:
    return UUID(hashlib.md5(name.encode()).hexdigest())


class Db:
    def __init__(self, conn):
        self.conn = conn

    def act_as(self, person: str, gym: str = GYM_A) -> None:
        """person is owner, staff, coach_user, member_user or superadmin."""
        user = "superadmin" if person == "superadmin" else f"{gym}:{person}"
        set_identity(self.conn, seed_id(user), seed_id(f"{gym}:gym"))

    def run(self, sql: str, **params):
        return self.conn.execute(text(sql), params)

    def value(self, sql: str, **params):
        return self.run(sql, **params).scalar()

    def refused(self, sql: str, because: str, **params) -> None:
        """The statement must fail, and for the expected reason."""
        savepoint = self.conn.begin_nested()
        with pytest.raises(DBAPIError) as error:
            self.run(sql, **params)
        savepoint.rollback()
        assert because in str(error.value.orig)


@pytest.fixture
def db():
    if not settings.database_url.get_secret_value():
        pytest.skip("DATABASE_URL is blank")
    with get_engine().connect() as conn:
        transaction = conn.begin()
        role = conn.execute(text("select current_user")).scalar()
        if role != "repdesk_api":
            pytest.exit(f"DATABASE_URL must use repdesk_api, not {role}. See docs/setup.md.", 1)
        yield Db(conn)
        transaction.rollback()

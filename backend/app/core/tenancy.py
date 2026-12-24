"""Opens the transaction a request runs in, as the signed-in user and their gym."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import bindparam

from app.core import db
from app.core.errors import AppError


@dataclass
class Context:
    """Who is asking, and the open transaction. Ids come from the database, never the request."""

    conn: Connection
    token: dict
    person: dict

    @property
    def role(self) -> str | None:
        return self.person["role"]

    @property
    def user_id(self) -> UUID:
        return UUID(self.person["user_id"])

    @property
    def gym_id(self) -> UUID:
        return UUID(self.person["gym_id"])

    @property
    def member_id(self) -> UUID | None:
        return self.person["member_id"] and UUID(self.person["member_id"])

    @property
    def coach_id(self) -> UUID | None:
        return self.person["coach_id"] and UUID(self.person["coach_id"])

    def run(self, sql: str, **params: Any):
        """Runs SQL. :gym is always the caller's gym, and dicts are sent as JSON."""
        statement = text(sql)
        if re.search(r":gym\b", sql):
            params.setdefault("gym", self.gym_id)
        json_params = [bindparam(k, type_=JSONB) for k, v in params.items() if isinstance(v, dict)]
        return self.conn.execute(statement.bindparams(*json_params), params)

    def all(self, sql: str, **params: Any) -> list[dict]:
        return [dict(row) for row in self.run(sql, **params).mappings()]

    def first(self, sql: str, **params: Any) -> dict | None:
        row = self.run(sql, **params).mappings().first()
        return dict(row) if row else None

    def one(self, sql: str, missing: str = "This was not found.", **params: Any) -> dict:
        row = self.first(sql, **params)
        if not row:
            raise AppError(404, missing)
        return row

    def value(self, sql: str, **params: Any) -> Any:
        return self.run(sql, **params).scalar()

    def audit(self, action: str, entity_type: str, entity_id: UUID | None = None, **details):
        """Use ids and amounts in details, not names or phone numbers."""
        gym = self.person["gym_id"]
        self.run(
            "insert into audit_log (gym_id, action, entity_type, entity_id, details)"
            " values (:gym_id, :action, :type, :id, :details)",
            gym_id=gym and UUID(gym),
            action=action,
            type=entity_type,
            id=entity_id,
            details={k: str(v) if isinstance(v, UUID) else v for k, v in details.items()},
        )


@contextmanager
def open_context(
    token: dict, slug: str | None = None, gym_id: UUID | None = None
) -> Iterator[Context]:
    with db.begin() as conn:
        person = conn.execute(
            text("select app.start_request(:auth, :slug, :gym)"),
            {"auth": UUID(token["sub"]), "slug": slug, "gym": gym_id},
        ).scalar()
        if not person:
            raise AppError(403, "This login is not linked to an account.")
        yield Context(conn, token, person)

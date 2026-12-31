"""API tests run real requests against the real database, as the demo people.

Everything happens in one transaction that is rolled back, so nothing is left behind.
Supabase sign-in is replaced: a token is just the person's name, and new logins borrow spare ones.
"""

import random
import time
from contextlib import contextmanager
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core import auth, db
from app.core.config import settings
from app.core.errors import AppError
from app.core.values import now
from app.main import app
from tests.seed import GYM_A, PEOPLE, SLUG_A, SLUG_B, seed_id


@pytest.fixture(autouse=True)
def one_day_only():
    """The dates of a test that runs past midnight would not match, so it waits until just after."""
    if (now() + timedelta(minutes=2, seconds=15)).date() > (now() - timedelta(seconds=15)).date():
        ready = (now() + timedelta(minutes=3)).replace(hour=0, minute=0, second=15, microsecond=0)
        time.sleep(max(0, (ready - now()).total_seconds()))


@pytest.fixture(scope="session")
def auth_ids() -> dict[str, UUID]:
    if not settings.database_url.get_secret_value():
        pytest.skip("DATABASE_URL is blank")
    users = auth.admin("GET", "/users?per_page=1000")["users"]
    ids = {u.get("email") or f"+{u['phone']}": UUID(u["id"]) for u in users}
    if PEOPLE["member"] not in ids:
        ids[PEOPLE["member"]] = ids.pop(random.choice([i for i in ids if i.startswith("spare")]))
    return ids


class FakeAuth:
    """Stands in for Supabase's login store."""

    def __init__(self, auth_ids: dict[str, UUID]):
        self.ids = auth_ids
        self.spare = [i for login, i in auth_ids.items() if login.startswith("spare")]
        random.shuffle(self.spare)  # tests running side by side would wait for the same login
        self.passwords: dict[UUID, str] = {}
        self.logins: dict[str, UUID] = dict(auth_ids)
        self.deleted: list[UUID] = []
        self.member_ready = False

    def create_login(self, login: str, password: str) -> UUID:
        if login in self.logins:
            raise AppError(409, "This login already exists.")
        new = self.spare.pop(0)
        self.logins[login], self.passwords[new] = new, password
        return new

    def set_password(self, auth_id: UUID, password: str) -> None:
        self.passwords[auth_id] = password

    def set_phone(self, auth_id: UUID, phone: str) -> None:
        self.logins = {k: v for k, v in self.logins.items() if v != auth_id} | {phone: auth_id}

    def set_email(self, auth_id: UUID, email: str) -> None:
        self.set_phone(auth_id, email)

    def delete_login(self, auth_id: UUID) -> None:
        self.deleted.append(auth_id)

    def sign_in(self, login: str, password: str) -> dict | None:
        auth_id = self.logins.get(login)
        if not auth_id or self.passwords.get(auth_id) != password:
            return None
        return {"access_token": "a", "refresh_token": "r", "user": {"id": str(auth_id)}}


class Api:
    def __init__(self, client: TestClient, conn, fake: FakeAuth):
        self.client, self.conn, self.auth = client, conn, fake

    def call(self, method: str, person: str | None, path: str, expect: int = 200, **kwargs):
        headers = {"Authorization": f"Bearer {person}"} if person else {}
        response = self.client.request(method, path, headers=headers, **kwargs)
        assert response.status_code == expect, (method, path, response.status_code, response.text)
        kind = response.headers.get("content-type", "")
        is_json = response.content and kind.startswith("application/json")
        return response.json() if is_json else response

    def get(self, person, path, expect=200, **kwargs):
        return self.call("GET", person, path, expect, **kwargs)

    def post(self, person, path, body=None, expect=200, **kwargs):
        return self.call("POST", person, path, expect, json=body, **kwargs)

    def put(self, person, path, body=None, expect=200):
        return self.call("PUT", person, path, expect, json=body)

    def member(self, person: str = "staff", gym: str = GYM_A, **body) -> str:
        """Adds a member through the API and returns their id."""
        body = {
            "key": str(uuid4()),
            "full_name": "Test Person",
            "phone": f"0311{uuid4().int % 10**7:07}",
            "create_login": False,
        } | body
        slug = SLUG_A if gym == GYM_A else SLUG_B
        return self.post(person, f"/gyms/{slug}/members", body, 201)["id"]

    def as_user(self, name: str, gym: str = GYM_A):
        """Sets who direct SQL runs as: owner, staff, coach_user, member_user or superadmin."""
        user = seed_id(name if name == "superadmin" else f"{gym}:{name}")
        self.sql(
            "select set_config('app.user_id', :u, true), set_config('app.gym_id', :g, true)",
            u=str(user),
            g=str(seed_id(f"{gym}:gym")),
        )

    def lend_member_login(self) -> None:
        """If the demo member has no login, they borrow a spare one until the test is rolled back.
        Signing in as "member" does this too. Not for every test: side by side, they would wait."""
        self.auth.member_ready = True
        user = seed_id(f"{GYM_A}:member_user")
        self.as_user("owner")
        if self.value("select auth_user_id from users where id = :id", id=user):
            return
        login = self.auth.ids[PEOPLE["member"]]
        self.sql("select app.issue_temp_password(:id, :login)", id=user, login=login)
        self.as_user("member_user")
        self.sql(
            "update users set must_change_password = false, temp_password_expires_at = null"
            " where id = :id",
            id=user,
        )

    def sql(self, statement: str, **params):
        return self.conn.execute(text(statement), params)

    def value(self, statement: str, **params):
        return self.sql(statement, **params).scalar()


@pytest.fixture(autouse=True)
def mfa_on(monkeypatch):
    """The step is on in tests, whatever backend/.env says. A test can turn it off."""
    monkeypatch.setattr(settings, "superadmin_mfa", True)


@pytest.fixture
def api(auth_ids, monkeypatch):
    fake = FakeAuth(auth_ids)

    def token(credentials=auth.Depends(auth.bearer)):
        if not credentials:
            raise AppError(401, "Please sign in.")
        name = credentials.credentials
        if name == "member" and not api.auth.member_ready:
            api.lend_member_login()
        # A name with "!" has not entered an authenticator code. An id is a login made in the test.
        login = PEOPLE.get(name.rstrip("!"))
        sub = str(auth_ids[login]) if login else name
        return {"sub": sub, "aal": "aal1" if name.endswith("!") else "aal2", "raw": name}

    for name in (
        "create_login",
        "set_password",
        "set_phone",
        "set_email",
        "delete_login",
        "sign_in",
    ):
        monkeypatch.setattr(auth, name, getattr(fake, name))
    monkeypatch.setattr(auth, "sign_out_others", lambda token: None)
    app.dependency_overrides[auth.read_token] = token

    with db.get_engine().connect() as conn:
        outer = conn.begin()

        @contextmanager
        def begin():
            with conn.begin_nested():
                yield conn

        monkeypatch.setattr(db, "begin", begin)
        api = Api(TestClient(app, raise_server_exceptions=False), conn, fake)
        yield api
        outer.rollback()
    app.dependency_overrides.clear()


@pytest.fixture
def worker(monkeypatch):
    """Runs the worker's jobs as its own database role, and rolls everything back."""
    from app.worker import db as worker_db

    if not settings.worker_database_url.get_secret_value():
        pytest.skip("WORKER_DATABASE_URL is blank")
    with worker_db.get_engine().connect() as conn:
        outer = conn.begin()

        @contextmanager
        def begin():
            with conn.begin_nested():
                yield conn

        monkeypatch.setattr(worker_db, "begin", begin)
        yield conn
        outer.rollback()

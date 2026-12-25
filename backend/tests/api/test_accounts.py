from uuid import uuid4

import pytest

from app.core import auth
from app.core.config import settings
from app.core.db import get_engine
from app.core.values import normalise_phone
from scripts.create_test_accounts import TEST_LOGINS
from tests.seed import GYM_A, GYM_B, PEOPLE, seed_id


def sign_in(api, login, password, expect=200):
    return api.post(None, "/auth/sign-in", {"login": login, "password": password}, expect)


def give_password(api, person, password="Correct-1"):
    api.auth.passwords[api.auth.logins[PEOPLE[person]]] = password


@pytest.mark.parametrize(
    ("typed", "saved"),
    [
        ("0300 1234567", "+923001234567"),
        ("+92 300-1234567", "+923001234567"),
        ("00923001234567", "+923001234567"),
        ("923001234567", "+923001234567"),
        ("3001234567", "+923001234567"),
        ("042 1234567", None),
        ("+14155550100", None),
        ("03001234", None),
    ],
)
def test_phone_numbers(typed, saved):
    assert normalise_phone(typed) == saved


@pytest.mark.parametrize(
    ("person", "role", "slug"),
    [
        ("owner", "owner", "iron-house"),
        ("staff", "staff", "iron-house"),
        ("coach", "coach", "iron-house"),
        ("member_b", "member", "lahore-fitness"),
        ("superadmin", None, None),
    ],
)
def test_sign_in_returns_role_and_gym(api, person, role, slug):
    give_password(api, person)
    login = PEOPLE[person].replace("+92", "0")
    me = sign_in(api, login, "Correct-1")["me"]
    assert (me["role"], me["gym_slug"]) == (role, slug)
    assert me["needs_mfa"] == (person == "superadmin")


def test_wrong_password_is_limited_per_account(api):
    give_password(api, "owner")
    give_password(api, "staff")
    for _ in range(5):
        sign_in(api, PEOPLE["owner"], "wrong", 401)
    # The right password no longer helps, but other people are not affected.
    sign_in(api, PEOPLE["owner"], "Correct-1", 429)
    sign_in(api, PEOPLE["staff"], "Correct-1")


def test_wrong_passwords_are_limited_per_address(api):
    for n in range(20):
        sign_in(api, f"nobody{n}@example.com", "wrong", 401)
    give_password(api, "owner")
    sign_in(api, PEOPLE["owner"], "Correct-1", 429)


def test_temporary_password_must_be_changed_first(api):
    give_password(api, "staff", "Temp-1234")
    api.as_user("owner")
    api.value("select app.issue_temp_password(:id)", id=seed_id(f"{GYM_A}:staff"))
    assert sign_in(api, PEOPLE["staff"], "Temp-1234")["me"]["must_change_password"]

    def change(current, new, expect):
        body = {"current_password": current, "new_password": new}
        return api.post("staff", "/auth/change-password", body, expect)

    change("Temp-1234", "short1", 422)
    change("Temp-1234", "Temp-1234", 422)
    assert "current password" in change("wrong", "Better-123", 422)["message"]
    change("Temp-1234", "Better-123", 204)
    assert not sign_in(api, PEOPLE["staff"], "Better-123")["me"]["must_change_password"]


def test_expired_temporary_password_is_refused(api):
    give_password(api, "staff", "Temp-1234")
    api.as_user("staff")
    api.sql(
        "update users set must_change_password = true,"
        " temp_password_expires_at = now() - interval '1 minute' where id = :id",
        id=seed_id(f"{GYM_A}:staff"),
    )
    assert sign_in(api, PEOPLE["staff"], "Temp-1234", 403)["code"] == "temp_expired"
    api.get("staff", "/auth/me", 403)


def test_who_may_reset_whom(api):
    """Staff reset members, the owner resets staff and coaches, the superadmin resets owners."""
    allowed = {
        "owner": {"staff", "coach_user", "member_user"},
        "staff": {"member_user"},
        "coach_user": set(),
        "member_user": set(),
        "superadmin": {"owner"},
    }
    for person, targets in allowed.items():
        for gym in (GYM_A, GYM_B):
            for target in ("owner", "staff", "coach_user", "member_user"):
                api.as_user(person)
                savepoint = api.conn.begin_nested()
                try:
                    api.value("select app.issue_temp_password(:id)", id=seed_id(f"{gym}:{target}"))
                    worked = True
                except Exception:
                    worked = False
                savepoint.rollback()
                expected = target in targets and (gym == GYM_A or person == "superadmin")
                assert worked == expected, (person, gym, target)


def test_suspended_gym_cannot_sign_in(api):
    give_password(api, "owner")
    api.as_user("superadmin")
    api.sql("update gyms set status = 'suspended' where slug = 'iron-house'")
    assert sign_in(api, PEOPLE["owner"], "Correct-1", 403)["code"] == "gym_paused"
    assert api.get("staff", "/auth/me", 403)["code"] == "gym_paused"


def test_unlinked_login_and_missing_token_are_refused(api):
    api.get(None, "/auth/me", 401)
    api.get(str(uuid4()), "/auth/me", 403)


def test_support_access_lasts_24_hours_at_most(api):
    api.as_user("superadmin")
    savepoint = api.conn.begin_nested()
    with pytest.raises(Exception, match="24 hours at most"):
        api.sql(
            "update gyms set support_access_until = now() + interval '25 hours'"
            " where slug = 'iron-house'"
        )
    savepoint.rollback()


def test_real_sign_in_and_token():
    """The only test here that uses the real Supabase sign-in: one email and one phone login."""
    password = settings.test_account_password.get_secret_value()
    if not password:
        pytest.skip("TEST_ACCOUNT_PASSWORD is blank")
    from types import SimpleNamespace

    # The gym "Test Browser" is only for tests, so nobody changes these two by hand.
    for login in (TEST_LOGINS["owner"], TEST_LOGINS["member"]):
        session = auth.sign_in(login, password)
        assert session, f"{login} cannot sign in. Run scripts.create_test_accounts first"
        claims = auth.read_token(SimpleNamespace(credentials=session["access_token"]))
        assert claims["sub"] == session["user"]["id"]
        assert claims["aal"] == "aal1"
    header, body, signature = session["access_token"].split(".")
    forged = f"{header}.{body[:-4]}AAAA.{signature}"
    with pytest.raises(auth.AppError):
        auth.read_token(SimpleNamespace(credentials=forged))
    assert auth.sign_in(TEST_LOGINS["owner"], "not-the-password") is None
    get_engine()

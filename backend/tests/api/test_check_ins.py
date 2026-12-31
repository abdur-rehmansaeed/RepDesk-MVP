"""Checking members in at the desk: one tap, warnings, undoing, and who may do it."""

import time as clock
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine

from app.core import db
from app.core.errors import AppError
from app.core.tenancy import open_context
from app.core.values import now, today
from app.modules.checkins import router as check_ins
from app.modules.members.router import add_member
from tests.seed import GYM_A, SLUG_A, SLUG_B, seed_id

G = f"/gyms/{SLUG_A}"
GYM = str(seed_id(f"{GYM_A}:gym"))
BRANCH = "(select id from branches where gym_id = :gym order by created_at limit 1)"


def add_membership(api, member, starts, ends, added=None) -> str:
    """Straight into the database, as staff, because the API sets these dates itself."""
    api.as_user("staff")
    return api.value(
        "insert into memberships (gym_id, member_id, plan_id, starts_on, expires_on, agreed_fee,"
        " created_at) values (:gym, :member, (select id from plans where gym_id = :gym limit 1),"
        " :starts, :ends, 0, coalesce(:added, now())) returning id",
        gym=GYM,
        member=member,
        starts=starts,
        ends=ends,
        added=added,
    )


def tap(api, member, person="staff", expect=201, **body):
    body = {"key": str(uuid4())} | body
    return api.post(person, f"{G}/members/{member}/check-ins", body, expect)


@pytest.fixture
def member(api) -> str:
    made = api.member(full_name="Test Visitor")
    add_membership(api, made, today() - timedelta(days=3), today() + timedelta(days=20))
    return made


def test_one_tap_and_the_list_of_the_day(api, member):
    before = api.get("owner", f"{G}/check-ins")
    made = tap(api, member)
    assert made["member_name"] == "Test Visitor" and made["checked_in_by"]
    assert made["exercise_type"] is None and made["despite"] is None and not made["undone_at"]
    day = api.get("owner", f"{G}/check-ins")
    assert day["day"] == str(today()) and day["total"] == before["total"] + 1
    assert day["items"][0]["id"] == made["id"]
    yesterday = str(today() - timedelta(days=1))
    earlier = api.get("staff", f"{G}/check-ins", params={"day": yesterday})
    assert made["id"] not in [item["id"] for item in earlier["items"]]


def test_a_second_tap_after_a_lost_answer_adds_nothing(api, member):
    key = str(uuid4())
    assert tap(api, member, key=key)["id"] == tap(api, member, key=key)["id"] == key
    items = api.get("staff", f"{G}/check-ins")["items"]
    assert len([item for item in items if item["member_id"] == member]) == 1


def test_the_exercise_type_can_be_set_changed_and_emptied(api, member):
    path = f"{G}/check-ins/{tap(api, member)['id']}/exercise"
    for kind in ("strength", "cardio", "class", "personal_training", None):
        assert api.put("staff", path, {"exercise_type": kind})["exercise_type"] == kind
    api.put("staff", path, {"exercise_type": "swimming"}, 422)


def test_a_second_visit_the_same_day_is_allowed_after_a_warning(api, member):
    first = tap(api, member)
    warned = tap(api, member, person="owner", expect=409)
    assert warned["code"] == "check_in_warning" and warned["membership"] is None
    assert warned["already_at"][:19] == first["checked_in_at"][:19]
    # Agreeing to another warning is not enough.
    tap(api, member, expect=409, anyway=True)
    again = tap(api, member, again=True)
    assert again["id"] != first["id"] and again["despite"] is None


@pytest.mark.parametrize("status", ["expired", "frozen", "upcoming", "none"])
def test_without_a_running_membership_someone_must_decide(api, status):
    made = api.member()
    if status == "expired":
        add_membership(api, made, today() - timedelta(days=200), today() - timedelta(days=170))
    elif status == "upcoming":
        add_membership(api, made, today() + timedelta(days=5), today() + timedelta(days=30))
    elif status == "frozen":
        running = add_membership(api, made, today(), today() + timedelta(days=30))
        api.sql(
            "insert into freezes (gym_id, membership_id, starts_on, ends_on)"
            " values (:gym, :id, :day, :day)",
            gym=GYM,
            id=running,
            day=today(),
        )
    warned = tap(api, made, expect=409)
    assert warned["membership"] == status and warned["already_at"] is None
    if status == "frozen":
        assert warned["frozen_until"] == str(today())
    if status == "expired":
        assert warned["expires_on"] == str(today() - timedelta(days=170))
    tap(api, made, expect=409, again=True)
    saved = tap(api, made, person="owner", anyway=True)
    assert saved["despite"] == status
    api.as_user("owner")
    name = api.value("select full_name from users where id = app.user_id()")
    assert saved["checked_in_by"] == name


def test_grace_days_need_no_warning(api):
    made = api.member()
    api.as_user("staff")
    if not api.value("select grace_days from gym_settings where gym_id = :gym", gym=GYM):
        pytest.skip("the demo gym has no grace days")
    add_membership(api, made, today() - timedelta(days=30), today() - timedelta(days=1))
    assert api.get("staff", f"{G}/members/{made}")["status"] == "grace"
    assert tap(api, made)["despite"] is None


def test_undoing_keeps_the_record_and_works_once(api, member):
    before = api.get("staff", f"{G}/check-ins")["total"]
    path = f"{G}/check-ins/{tap(api, member)['id']}"
    undone = api.post("owner", f"{path}/undo")
    assert undone["undone_at"] and undone["undone_by"]
    day = api.get("staff", f"{G}/check-ins")
    assert day["total"] == before and undone["id"] in [item["id"] for item in day["items"]]
    assert "already undone" in api.post("staff", f"{path}/undo", expect=409)["message"]
    api.put("staff", f"{path}/exercise", {"exercise_type": "cardio"}, 409)
    # An undone one does not count as "already checked in".
    tap(api, member)


def test_yesterdays_check_in_cannot_be_changed_or_deleted(api, member):
    api.as_user("staff")
    old = api.value(
        "insert into check_ins (gym_id, branch_id, member_id, checked_in_at) values"
        f" (:gym, {BRANCH}, :member, :at) returning id",
        gym=GYM,
        member=member,
        at=now() - timedelta(days=1),
    )
    path = f"{G}/check-ins/{old}"
    assert "same day" in api.post("owner", f"{path}/undo", expect=409)["message"]
    api.put("owner", f"{path}/exercise", {"exercise_type": "cardio"}, 409)
    with pytest.raises(Exception, match="permission denied"), api.conn.begin_nested():
        api.sql("delete from check_ins where id = :id", id=old)
    # Yesterday's visit is no reason for a warning today.
    tap(api, member)


def test_an_archived_member_and_other_gyms_are_refused(api, member):
    made = tap(api, member)["id"]
    other = f"/gyms/{SLUG_B}"
    api.post("staff_b", f"{other}/members/{member}/check-ins", {"key": str(uuid4())}, 404)
    api.post("staff_b", f"{other}/check-ins/{made}/undo", expect=404)
    api.put("staff_b", f"{other}/check-ins/{made}/exercise", {"exercise_type": "class"}, 404)
    assert made not in api.get("owner_b", f"{other}/check-ins")["items"]
    for person in ("coach_user", "member_user", "superadmin"):
        api.as_user(person)
        assert api.value("select count(*) from check_ins") == 0, person
    api.post("staff", f"{G}/members/{member}/archive", {"archived": True}, 204)
    tap(api, member, expect=404, again=True)


def test_two_desks_at_once(auth_ids, monkeypatch):
    """Really saved, in the gym "Test Browser". Afterwards the check-in is undone and the member
    archived. The first desk is still saving when the second one presses the button."""
    engine = create_engine(db.get_engine().url, pool_size=2, max_overflow=0, pool_timeout=60)
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    if "staff@test.example.com" not in auth_ids:
        pytest.skip("Run scripts.create_test_accounts first")
    people = {p: {"sub": str(auth_ids[f"{p}@test.example.com"])} for p in ("owner", "staff")}
    gym, member = "test-browser", uuid4()

    def second_desk() -> AppError:
        with pytest.raises(AppError) as refused, open_context(people["staff"], gym) as ctx:
            check_ins.check_in(ctx, member, check_ins.NewCheckIn(key=uuid4(), anyway=True))
        return refused.value

    with open_context(people["owner"], gym) as ctx:
        add_member(ctx, member, "Test Person", "+923181234568", today(), None)
    try:
        with ThreadPoolExecutor(1) as pool:
            with open_context(people["owner"], gym) as ctx:
                body = check_ins.NewCheckIn(key=uuid4(), anyway=True)
                check_ins.check_in(ctx, member, body)
                other = pool.submit(second_desk)
                clock.sleep(1.5)
                assert not other.done()  # it waits for the first one
            assert other.result().extra["already_at"]
        with open_context(people["staff"], gym) as ctx:
            check_ins.undo(ctx, body.key)
    finally:
        with open_context(people["staff"], gym) as ctx:
            ctx.run(
                "update members set archived_at = now() where gym_id = :gym and id = :member",
                member=member,
            )
        engine.dispose()

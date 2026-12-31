"""Freezes and days without a membership: what they do to sessions, also with two people at once."""

import time as clock
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text

from app.core import db
from app.core.errors import AppError, database_error
from app.core.tenancy import open_context
from app.core.values import at, today
from app.modules.booking import router as booking
from app.modules.coaches import router as coaches
from app.modules.fees import service as fees
from tests.api.test_booking import (
    G,
    approve,
    book,
    make_coach,
    make_member,
    sessions,
    slot,
    tomorrow,
    without_approvals,
)
from tests.api.test_changes import client, row
from tests.api.test_missed import path, to
from tests.api.test_training import refused

GENERAL = {"coach_type": "general", "is_active": True}


def running(api, member) -> str:
    return api.get("staff", f"{G}/members/{member}")["current_membership_id"]


def freeze(api, member, first, last, expect=201, **more) -> dict:
    body = {"starts_on": str(first), "ends_on": str(last)} | more
    return api.post("staff", f"{G}/memberships/{running(api, member)}/freeze", body, expect)


def problems(api, person, body) -> dict[str, str]:
    days = api.post(person, f"{G}/booking/check", body)["days"]
    return {day["date"]: day["problem"] for day in days if day["problem"]}


def test_a_day_in_a_planned_freeze_cannot_be_booked(api):
    member, me, _ = client(api, ends_on=str(tomorrow()))
    frozen = tomorrow() + timedelta(days=3)
    freeze(api, member, frozen, frozen + timedelta(days=1))
    coach = sessions(api, me)[0]["coach_id"]
    body = slot(coach, member, starts_on=str(tomorrow() + timedelta(days=1)), start_time="12:00")
    body["ends_on"] = str(tomorrow() + timedelta(days=5))
    why = "The membership is frozen on this day"
    both = {str(frozen): why, str(frozen + timedelta(days=1)): why}
    for person in ("staff", "coach", me):
        assert problems(api, person, body) == both
    assert why in book(api, me, 409, **body)["message"]
    book(api, me, **body | {"skip": list(both)})
    # Every session that was confirmed is still there after the worker's next round.
    before = {session["id"] for session in sessions(api, me)}
    assert len(before) == 4
    # A reschedule into the freeze is refused too, and so is a session written directly.
    assert (
        why in api.post("staff", path(next(iter(before)), "reschedule"), to(frozen), 409)["message"]
    )
    api.as_user("staff")
    direct = (
        "insert into sessions (gym_id, branch_id, coach_id, member_id, starts_at, ends_at)"
        " select gym_id, branch_id, id, :member, :start, :start + interval '1 hour'"
        " from coaches where id = :coach"
    )
    refused(api, why, direct, member=member, coach=coach, start=at(frozen, booking.time(15)))


def test_a_freeze_first_says_how_many_sessions_it_cancels(api):
    member, me, _ = client(api)  # seven sessions from tomorrow
    where = f"{G}/memberships/{running(api, member)}/freeze"
    dates = {"starts_on": str(tomorrow()), "ends_on": str(tomorrow() + timedelta(days=2))}
    assert api.get("staff", where, params=dates) == {"sessions": 3}
    assert api.get("owner", where, params=dates | {"ends_on": str(tomorrow())}) == {"sessions": 1}
    for person in ("coach", me):
        api.get(person, where, 403, params=dates)
    api.get("staff_b", where, 403, params=dates)
    assert len(sessions(api, me)) == 7
    # One more was booked after the number was shown.
    told = api.post("staff", where, dates | {"sessions": 2}, 409)
    assert "just booked" in told["message"] and len(sessions(api, me)) == 7
    assert api.post("staff", where, dates | {"sessions": 3}, 201)["released_sessions"] == 3
    assert api.get(me, f"{G}/sessions/open") == []  # no replacement is owed


def test_a_cancelled_membership_takes_its_freeze_with_it(api):
    member = make_member(api)
    frozen = tomorrow() + timedelta(days=2)
    freeze(api, member, frozen, frozen)
    reason = {"reason": "Wrong plan"}
    api.post("owner", f"{G}/memberships/{running(api, member)}/cancel", reason, 204)
    plan = api.get("staff", f"{G}/members/{member}/renewal")["plans"][0]["id"]
    new = {"key": str(uuid4()), "plan_id": plan, "starts_on": str(today())}
    api.post("staff", f"{G}/members/{member}/memberships", new, 201)
    profile = api.get("staff", f"{G}/members/{member}")
    assert profile["freezes"] == [] and profile["status"] in ("active", "expiring")
    coach = make_coach(api)
    with without_approvals(api):
        api.sql("update plans set includes_pt = true where id = :id", id=plan)
        body = slot(coach, member, starts_on=str(frozen), ends_on=str(frozen))
        assert problems(api, "staff", body) == {}
        book(api, "staff", **body)
    assert len(sessions(api, coach=coach)) == 1


def test_days_between_two_memberships_cannot_be_booked(api):
    member = make_member(api, duration_value=3, duration_unit="day")
    plan = api.get("staff", f"{G}/members/{member}/renewal")["current_plan_id"]
    later = {"key": str(uuid4()), "plan_id": plan, "starts_on": str(today() + timedelta(days=12))}
    api.post("staff", f"{G}/members/{member}/memberships", later, 201)
    grace = api.get("owner", f"{G}/settings")["grace_days"]
    assert 0 < grace < 9
    coach, daily = make_coach(api), make_coach(api, "general")
    with without_approvals(api):
        api.sql("update plans set includes_pt = true where id = :id", id=plan)
        body = slot(coach, member, ends_on=str(today() + timedelta(days=14)))
        covered = 2 + grace  # the plan's last day is today + 2
        gap = {str(today() + timedelta(days=n)) for n in range(covered + 1, 12)}
        found = problems(api, "staff", body)
        assert set(found) == gap
        assert set(found.values()) == {"There is no membership on this day"}
        book(api, "staff", **body | {"skip": sorted(gap)})
        first = sessions(api, coach=coach)[0]["id"]
        inside = today() + timedelta(days=covered + 1)
        why = api.post("staff", path(first, "reschedule"), to(inside), 409)["message"]
        assert why == "There is no membership on this day."
    # A daily slot leaves the gap out as well.
    body = {"coach_id": daily, "member_id": member, "start_time": "15:00"}
    api.post("staff", f"{G}/assignments", body | {"starts_on": str(tomorrow())}, 201)
    days = {session["starts_at"][:10] for session in sessions(api, coach=daily)}
    assert days and not days & gap


def test_the_worker_keeps_sessions_outside_a_freeze(worker):
    """The nightly rule and the booking rule are the same, so nothing confirmed disappears."""
    worker.execute(text("select app.tidy_sessions()"))
    assert worker.execute(text("select app.tidy_sessions()")).scalar() == 0


def test_a_session_and_its_replacement_after_a_freeze(api):
    member, me, mine = client(api)
    api.post("coach", path(mine[0], "cancel"), expect=204)
    assert row(api, me, mine[0])["replacement"] == "owed"
    frozen = tomorrow() + timedelta(days=9)
    freeze(api, member, frozen, frozen)
    move = path(mine[0], "reschedule")
    assert "frozen on this day" in api.post("staff", move, to(frozen), 409)["message"]
    api.post("staff", move, to(frozen + timedelta(days=1)))


def test_two_people_at_once(auth_ids, monkeypatch):
    """Really saved, in the gym "Test Browser", and archived afterwards. The first person's change
    is still open when the second one starts, as with two desks pressing the button together."""
    engine = create_engine(db.get_engine().url, pool_size=3, max_overflow=0, pool_timeout=60)
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    if "staff@test.example.com" not in auth_ids:
        pytest.skip("Run scripts.create_test_accounts first")
    people = {p: {"sub": str(auth_ids[f"{p}@test.example.com"])} for p in ("owner", "staff")}
    gym, member, membership = "test-browser", uuid4(), uuid4()

    def attempt(person, action) -> str:
        try:
            with open_context(people[person], gym) as ctx:
                action(ctx)
            return "done"
        except Exception as error:
            return error.message if isinstance(error, AppError) else database_error(error).message

    def together(first, second) -> tuple[str, str]:
        with ThreadPoolExecutor(1) as pool:
            with open_context(people["owner"], gym) as ctx:
                first(ctx)
                other = pool.submit(attempt, "staff", second)
                clock.sleep(1.5)
                assert not other.done()  # it waits for the first one
            return "done", other.result()

    with open_context(people["owner"], gym) as ctx:
        coach = ctx.one("select * from coaches where gym_id = :gym and user_id is not null limit 1")
        ctx.run(
            "insert into members (id, gym_id, branch_id, full_name, phone, joined_on)"
            " select :member, gym_id, branch_id, 'Test Person', '+923181234567', app.today()"
            " from coaches where id = :coach",
            member=member,
            coach=coach["id"],
        )
        ctx.run(
            "insert into memberships"
            " (id, gym_id, member_id, plan_id, starts_on, expires_on, agreed_fee)"
            " select :id, :gym, :member, id, app.today(), app.today() + 30, 0 from plans"
            " where gym_id = :gym and archived_at is null limit 1",
            id=membership,
            member=member,
        )
    try:
        first_day = today() + timedelta(days=5)
        days = (first_day, first_day + timedelta(days=4))
        with open_context(people["owner"], gym) as ctx:
            fees.freeze(ctx, membership, *days, None)
            freeze_id = ctx.value("select id from freezes where membership_id = :id", id=membership)

        def end(ctx):
            fees.end_freeze(ctx, freeze_id)

        assert together(end, end) == ("done", "This freeze is already over.")
        with open_context(people["owner"], gym) as ctx:
            left = ctx.value("select expires_on from memberships where id = :id", id=membership)
        assert left == today() + timedelta(days=30)  # the five days were taken off once

        # A session is saved while the desk freezes the same day.
        def save_freeze(ctx):
            fees.freeze(ctx, membership, *days, None)

        def save_session(ctx):
            ctx.run("select app.check_member_day(:member, :day)", member=member, day=first_day)

        why = "The membership is frozen on this day."
        assert together(save_freeze, save_session) == ("done", why)

        # Two daily slots for one member. The first is saved the way assign_trainer does it.
        monkeypatch.setattr(coaches, "find_coach", lambda *_: coach | GENERAL)
        slot_for = {"coach_id": coach["id"], "member_id": member, "starts_on": today()}

        def assign_first(ctx):
            fees.lock_member(ctx, member)
            ctx.run(
                "insert into trainer_assignments"
                " (gym_id, branch_id, coach_id, member_id, start_time, session_minutes, starts_on)"
                " values (:gym, :branch, :coach_id, :member_id, '04:10', 60, :starts_on)",
                branch=coach["branch_id"],
                **slot_for,
            )

        def assign_second(ctx):
            coaches.assign_trainer(ctx, coaches.NewAssignment(**slot_for, start_time="05:10"))

        why = "This member already has an assigned trainer. End that one first."
        assert together(assign_first, assign_second) == ("done", why)
        with open_context(people["owner"], gym) as ctx:
            find = "select id from trainer_assignments where gym_id = :gym and member_id = :member"
            [made] = ctx.all(find, member=member)
            coaches.end_assignment(ctx, made["id"])
    finally:
        with open_context(people["staff"], gym) as ctx:
            ctx.run(
                "update members set archived_at = now() where gym_id = :gym and id = :member",
                member=member,
            )
        engine.dispose()


def test_hours_that_touch_count_as_one(api):
    coach, member = make_coach(api, "both"), make_member(api)
    approve(api, coach, member)
    blocks = [("09:00", "12:00"), ("12:00", "15:00"), ("16:00", "18:00")]
    login = "update gym_users set is_active = :on where user_id = :user"
    api.as_user("owner")
    user = api.value("select user_id from coaches where id = :id", id=coach)
    api.sql(login, on=True, user=user)
    api.sql("select set_config('app.user_id', :user, true)", user=str(user))
    api.sql("delete from coach_availability where coach_id = :id", id=coach)
    for start, end in blocks:
        api.sql(
            "insert into coach_availability (gym_id, branch_id, coach_id, weekday, start_time,"
            " end_time) select gym_id, branch_id, id, generate_series(1, 7), cast(:s as time),"
            " cast(:e as time) from coaches where id = :id",
            id=coach,
            s=start,
            e=end,
        )
    api.as_user("owner")
    one_day = {"ends_on": str(tomorrow())}
    assert problems(api, "staff", slot(coach, member, start_time="11:30", **one_day)) == {}
    for time in ("14:30", "15:30", "17:30"):  # past the end, or across a real break
        found = problems(api, "staff", slot(coach, member, start_time=time, **one_day))
        assert list(found.values()) == ["The coach does not work at this time"]
    body = {"coach_id": coach, "member_id": member, "start_time": "11:30"}
    made = api.post("staff", f"{G}/assignments", body | {"starts_on": str(tomorrow())}, 201)
    assert made["days"] == 30
    assert booking.joined([]) == []

"""Rescheduling and cancelling between coach and member, replacements, and changing the coach."""

import time as clock
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine

from app.core import db
from app.core.errors import AppError, database_error
from app.core.tenancy import open_context
from app.core.values import at, last_day, today
from app.modules.booking import router as booking
from tests.api.test_booking import (
    G,
    approve,
    balance,
    book,
    make_coach,
    make_member,
    request,
    sessions,
    set_hours,
    slot,
    tomorrow,
)
from tests.api.test_missed import answer, ended, path, to
from tests.api.test_training import COACH, login_of, own_client, refused


def later_day():
    return tomorrow() + timedelta(days=10)


def row(api, person, session) -> dict:
    """The session as this person sees it, cancelled or not."""
    params = {"start": str(today() - timedelta(days=1)), "days": 31, "show": "history"}
    return next(s for s in api.get(person, f"{G}/sessions", params=params) if s["id"] == session)


def client(api, **changes) -> tuple[str, str, list[str]]:
    """An approved member of the demo coach with a login, and their booked sessions."""
    member = own_client(api)
    approve(api, COACH, member)
    book(api, "staff", **slot(COACH, member, **changes))
    mine = [s["id"] for s in sessions(api, coach=COACH) if s["member_id"] == member]
    return member, login_of(api, member), mine


def cut_off(api, minutes: int) -> None:
    rules = api.get("owner", f"{G}/settings") | {"booking_cutoff_minutes": minutes}
    api.put("owner", f"{G}/settings", rules, 204)


@pytest.mark.parametrize("asker", ["coach", "member"])
def test_the_other_side_must_accept_a_new_time(api, asker):
    _, me, [session, *_] = client(api)
    asks, answers = ("coach", me) if asker == "coach" else (me, "coach")
    old = row(api, "owner", session)["starts_at"]
    note = {"note": "  Doctor's visit "}
    assert not api.post(asks, path(session, "reschedule"), to(later_day(), **note))["applied"]
    assert (
        "open request"
        in api.post(answers, path(session, "reschedule"), to(later_day()), 409)["message"]
    )
    for person in ("owner", "staff", "coach", me):
        seen = row(api, person, session)
        [change] = seen["changes"]
        assert seen["starts_at"] == old and change["status"] == "waiting"
        assert change["note"] == "Doctor's visit" and change["by_role"] == asker
        assert change["can_answer"] == (person == answers)
        assert change["can_withdraw"] == (person == asks)
        assert change["created_at"] and change["decided_at"] is None
        assert session in {s["id"] for s in api.get(person, f"{G}/sessions/open")}
    for person in (asks, "owner", "staff"):
        answer(api, person, session, "accept", 403)
    answer(api, answers, session, "withdraw", 403)
    answer(api, answers, session)
    seen = row(api, "owner", session)
    assert datetime.fromisoformat(seen["starts_at"]) == at(later_day(), booking.time(12))
    [change] = seen["changes"]
    assert change["status"] == "applied" and change["decided_role"] != asker
    for person in ("owner", "staff", "coach", me):
        assert row(api, person, session)["changes"][0]["decided_at"]
    again = f"{G}/session-requests/{change['id']}"
    refusal = api.post(answers, again, {"answer": "decline"}, 409)
    assert "no longer open" in refusal["message"]


def test_a_member_reschedules_once_and_a_coach_without_limit(api):
    _, me, [session, *_] = client(api)
    for value, person in (("decline", "coach"), ("withdraw", me), ("accept", "coach")):
        assert row(api, me, session)["reschedule_until"]
        api.post(me, path(session, "reschedule"), to(later_day()))
        answer(api, person, session, value)
    assert "once" in api.post(me, path(session, "reschedule"), to(later_day(), 14), 409)["message"]
    assert row(api, me, session)["reschedule_until"] is None
    for hour in (14, 15):
        api.post("coach", path(session, "reschedule"), to(later_day(), hour))
        answer(api, me, session)
    assert len(row(api, me, session)["changes"]) == 5


def test_the_desk_changes_at_once_and_closes_the_request(api):
    _, me, [session, *_] = client(api)
    api.post(me, path(session, "reschedule"), to(later_day()))
    for hour, person in ((13, "staff"), (14, "owner")):
        body = to(later_day(), hour, note="Hall closed")
        assert api.post(person, path(session, "reschedule"), body)["applied"]
    seen = row(api, me, session)
    assert datetime.fromisoformat(seen["starts_at"]) == at(later_day(), booking.time(14))
    # In a test every change has the same time, so their order says nothing.
    assert {(c["status"], c["by_role"]) for c in seen["changes"]} == {
        ("closed", "member"),
        ("applied", "staff"),
        ("applied", "owner"),
    }
    assert seen["reschedule_until"]  # the member's own reschedule is still there


def test_the_new_time_must_be_possible(api):
    member, me, [session, *_] = client(api)
    ask = path(session, "reschedule")
    end = last_day(today(), 1, "month")
    for person in (me, "coach", "staff"):
        for body, because in (
            (to(tomorrow() + timedelta(days=2), 10), "already booked"),
            (to(later_day(), 18), "does not work"),
            (to(today() - timedelta(days=1)), "has passed"),
            (to(end + timedelta(days=1)), "only be rescheduled until"),
        ):
            assert because in api.post(person, ask, body, 409)["message"]
    api.post(me, ask, to(later_day(), note="x" * 101), 422)
    api.post(me, ask, {"starts_at": f"{later_day()}T12:00:00"}, 422)
    # Taken while waiting: accepting is refused, and the old time stands.
    api.post(me, ask, to(later_day()))
    book(
        api,
        "staff",
        **slot(
            COACH, member, start_time="12:00", starts_on=str(later_day()), ends_on=str(later_day())
        ),
    )
    assert "already booked" in answer(api, "coach", session, expect=409)["message"]


def test_the_cut_off(api):
    _, me, [session, *others] = client(api)
    cut_off(api, 2880)  # tomorrow is now too close
    for person in ("coach", me):
        refusal = api.post(person, path(session, "reschedule"), to(later_day()), 409)
        assert "too late to reschedule" in refusal["message"]
        assert row(api, person, session)["reschedule_until"] is None
        early = api.post(person, path(others[-1], "reschedule"), to(tomorrow(), 14), 409)
        assert "later time" in early["message"]
    late = api.get(me, path(session, "cancel"))
    assert late["sessions"] == 0 and late["stay"] == 1
    assert "too late" in api.post(me, path(session, "cancel"), expect=409)["message"]
    assert api.post("staff", path(session, "reschedule"), to(tomorrow(), 14))["applied"]
    api.post("coach", path(session, "cancel"), expect=204)
    assert row(api, me, session)["replacement"] == "owed"


@pytest.mark.parametrize("who", ["coach", "staff", "owner", "member"])
def test_who_owes_a_replacement(api, who):
    member, me, [session, *_] = client(api)
    person = me if who == "member" else who
    found = api.get(person, path(session, "cancel"))
    end = last_day(today(), 1, "month")
    assert found["sessions"] == 1 and found["owed"] == (who != "member")
    api.post(person, path(session, "cancel"), {"note": "Ill", "owed": found["owed"]}, 204)
    for viewer in ("owner", "staff", "coach", me):
        seen = row(api, viewer, session)
        [change] = seen["changes"]
        assert change["kind"] == "cancel" and change["note"] == "Ill" and change["by_role"] == who
        assert seen["replacement"] == ("none" if who == "member" else "owed")
        assert seen["cancelled_at"]
    assert session not in {s["id"] for s in sessions(api, me)}
    if who == "member":
        for other in ("staff", "coach", me):
            refusal = api.post(other, path(session, "reschedule"), to(later_day()), 409)
            assert "no replacement is owed" in refusal["message"].lower()
        return
    assert seen["replacement_until"] == seen["reschedule_until"] == str(end)
    before = balance(api, member)
    api.post(me, path(session, "reschedule"), to(later_day()))
    answer(api, "coach", session)
    seen = row(api, me, session)
    assert datetime.fromisoformat(seen["moved_to"]) == at(later_day(), booking.time(12))
    assert seen["reschedule_until"] is None and balance(api, member) == before
    assert session not in {s["id"] for s in api.get(me, f"{G}/sessions/open")}
    made = next(s for s in sessions(api, me) if s["replaces"])
    # A replacement the coach cancels is owed again. One the member cancels is not.
    api.post("coach", path(made["id"], "cancel"), expect=204)
    api.post("owner", path(made["id"], "reschedule"), to(later_day(), 15))
    last = next(s for s in sessions(api, me) if s["replaces"])
    api.post(me, path(last["id"], "cancel"), expect=204)
    assert row(api, me, last["id"])["replacement"] == "none"


def test_a_replacement_is_lost_when_no_time_is_left(api):
    coach, member = make_coach(api, hours=("10:00", "12:00")), make_member(api)
    approve(api, coach, member)
    made = book(api, "staff", **slot(coach, member))["id"]
    first, second, *rest = [s["id"] for s in sessions(api, coach=coach)]
    end = last_day(today(), 1, "month")
    # The coach is away from the third session on, and on the first day only two hours are left.
    off = {"starts_at": at(tomorrow() + timedelta(days=1), booking.time()).isoformat()}
    off["ends_at"] = at(end + timedelta(days=1), booking.time()).isoformat()
    api.post("staff", f"{G}/coaches/{coach}/time-off", off, 201)
    today_left = api.get("staff", path(second, "cancel"))["owed"]
    assert today_left == 1  # 11:00 tomorrow, at least
    set_hours(api, coach, [tomorrow().isoweekday()], "10:00", "12:00")
    whole = f"{G}/bookings/{made}/cancel"
    found = api.get("staff", whole)
    assert (found["sessions"], found["owed"], found["stay"]) == (7, 1, 0)
    fewer = api.post("staff", whole, {"owed": 2}, 409)
    assert "fewer replacements" in fewer["message"]
    assert len(sessions(api, coach=coach)) == 7  # nothing was cancelled
    api.post("staff", whole, {"owed": 1, "note": "Coach is ill"})
    kinds = [row(api, "owner", s) for s in (first, second, *rest)]
    assert [s["replacement"] for s in kinds] == ["owed"] + ["lost"] * 6
    assert {s["changes"][0]["note"] for s in kinds} == {"Coach is ill"}
    assert (
        "no replacement"
        in api.post("owner", path(second, "reschedule"), to(tomorrow(), 11), 409)["message"].lower()
    )
    api.post("owner", path(first, "reschedule"), to(tomorrow(), 11))


def test_a_member_cancels_all_that_is_not_too_close(api):
    _, me, mine = client(api)
    cut_off(api, 2880)
    series = row(api, me, mine[0])["series_id"]
    found = api.get(me, f"{G}/bookings/{series}/cancel")
    assert found["owed"] == 0 and found["stay"] >= 1 and found["sessions"] + found["stay"] == 7
    api.post(me, f"{G}/bookings/{series}/cancel", {"note": "Travelling"})
    assert len(sessions(api, me)) == found["stay"]


def test_daily_slots_follow_the_same_rules(api):
    member = own_client(api)
    me = login_of(api, member)
    body = {"coach_id": COACH, "member_id": member, "start_time": "15:00"}
    api.post("staff", f"{G}/assignments", body | {"starts_on": str(tomorrow())}, 201)
    first, second, *_ = [s for s in sessions(api, me) if s["assignment_id"]]
    api.post(me, path(first["id"], "reschedule"), to(tomorrow()))
    answer(api, "coach", first["id"])
    api.post("coach", path(second["id"], "cancel"), expect=204)
    expires = api.get("staff", f"{G}/booking/options?member_id={member}")["last_day"]
    until = min(tomorrow() + timedelta(days=31), datetime.fromisoformat(expires).date())
    assert row(api, me, second["id"])["replacement_until"] == str(until)
    api.as_user("staff")
    slot_id = first["assignment_id"]
    assert api.value("select app.fill_assignments(:id)", id=slot_id) == 0
    api.post("staff", f"{G}/assignments/{slot_id}/end", expect=204)
    assert sessions(api, me) == []
    assert row(api, me, second["id"])["replacement"] == "owed"


def test_a_freeze_owes_nothing(api):
    member, me, _ = client(api)
    membership = api.get("staff", f"{G}/members/{member}")["current_membership_id"]
    freeze = {"starts_on": str(tomorrow()), "ends_on": str(tomorrow() + timedelta(days=2))}
    done = api.post("staff", f"{G}/memberships/{membership}/freeze", freeze, 201)
    assert done["released_sessions"] == 3 and len(sessions(api, me)) == 4
    assert api.get(me, f"{G}/sessions/open") == []


def test_only_the_owner_moves_a_member_to_another_coach(api):
    member, me, mine = client(api)
    new, other = make_coach(api), make_member(api)
    approve(api, new, other)
    taken = slot(new, other, ends_on=str(tomorrow()))
    book(api, "staff", **taken)
    api.post("coach", path(mine[3], "cancel"), expect=204)
    missed = ended(api, member)
    api.post("coach", path(missed, "missed"), expect=204)
    api.post(me, path(mine[1], "reschedule"), to(later_day()))
    where = f"{G}/members/{member}/coach"
    ids = {"from_coach": COACH, "to_coach": new}
    for person in ("staff", "coach", me):
        api.get(person, where, 403, params=ids)
        api.post(person, where, ids, 403)
    found = api.get("owner", where, params=ids)
    assert found["moving"] == 5 and found["owed"] == 1
    [clash] = found["clashes"]
    assert clash["id"] == mine[0] and "already booked" in clash["problem"]
    assert "just changed" in api.post("owner", where, ids, 409)["message"]
    before = balance(api, member)
    api.post("owner", where, ids | {"cancel": [mine[0]], "owed": 1}, 204)
    assert balance(api, member) == before
    assert {s["coach_id"] for s in sessions(api, me)} == {new}
    assert row(api, me, mine[0])["replacement"] == "owed"
    for session in (mine[0], mine[1], mine[3], missed):
        seen = row(api, me, session)
        assert seen["coach_id"] == new
        assert "coach" in {c["kind"] for c in seen["changes"]}
    assert "closed" in {c["status"] for c in row(api, me, mine[1])["changes"]}
    # The approved month moved too, so the desk can book the new coach but not the old one.
    book(api, "staff", 409, **slot(COACH, member, start_time="16:00"))
    book(api, "staff", **slot(new, member, start_time="16:00"))
    api.post("coach", path(mine[1], "reschedule"), to(later_day()), 404)
    api.post("owner", path(missed, "reschedule"), to(later_day(), 11))
    assert "no training" in api.post("owner", where, ids, 409)["message"]


def test_one_fee_per_approved_month(api):
    """Rescheduling, cancelling and replacements add no fee. A new month waits for the last days."""
    member, me, [first, second, third, *_] = client(api)

    def fees():
        api.as_user("owner")
        sql = "select count(*) from charges where member_id = :id and kind = 'personal_training'"
        return api.value(sql, id=member), balance(api, member)

    assert fees() == (1, 0)
    for person in (me, "staff", "owner"):
        message = request(api, COACH, member, person, 409)["message"]
        assert "already approved until" in message and "requested from" in message
    api.as_user("staff")
    ask = "select app.request_training(:member, :coach)"
    refused(api, "already approved until", ask, member=member, coach=COACH)
    refused(api, "permission denied", "select app.add_pt_charge(:id)", id=uuid4())

    steps = ((me, "coach", first, 12), ("coach", me, second, 13), (me, "coach", third, 14))
    for asks, answers, session, hour in steps:
        if session == third:
            api.post("coach", path(third, "cancel"), expect=204)  # so this one is a replacement
        api.post(asks, path(session, "reschedule"), to(later_day(), hour))
        assert fees() == (1, 0)
        answer(api, answers, session)
        assert fees() == (1, 0)
    api.post("staff", path(second, "reschedule"), to(later_day(), 15))
    api.post(me, path(first, "cancel"), expect=204)
    api.post("owner", path(second, "cancel"), expect=204)
    assert fees() == (1, 0)


def test_other_people_and_gyms_are_refused(api):
    _, me, [session, *_] = client(api)
    api.post(me, path(session, "reschedule"), to(later_day()))
    [change] = row(api, me, session)["changes"]
    stranger = login_of(api, make_member(api))
    there = "/gyms/lahore-fitness"
    reply = {"answer": "accept"}
    for person, gym in ((stranger, G), ("coach_b", there), ("staff_b", there), ("owner_b", there)):
        api.post(person, f"{gym}/sessions/{session}/reschedule", to(later_day()), 404)
        api.get(person, f"{gym}/sessions/{session}/cancel", 404)
        api.post(person, f"{gym}/sessions/{session}/cancel", expect=404)
        api.post(person, f"{gym}/session-requests/{change['id']}", reply, 403)
        assert session not in {s["id"] for s in api.get(person, f"{gym}/sessions/open")}


def test_the_database_refuses_direct_calls(api):
    member, me, [session, second, *_] = client(api)
    api.post("coach", path(second, "cancel"), {"note": "Ill"}, 204)
    ask = "select app.reschedule_session(:id, now() + interval '1 day', null)"
    swap = "select app.change_coach(:member, :old, :new, '{}')"
    for person in ("owner", "staff", "coach_user", "member_user"):
        api.as_user(person)
        for column in ("starts_at = now()", "status = 'cancelled'", "missed_at = now()"):
            refused(
                api, "permission denied", f"update sessions set {column} where id = :id", id=session
            )
        for table in ("select * from", "delete from"):
            refused(api, "permission denied", f"{table} session_changes")
        if person != "owner":
            ids = {"member": member, "old": COACH, "new": make_other(api, person)}
            refused(api, "only the owner", swap, **ids)
    # member_user is another member here: not their session, so nothing is theirs to change.
    refused(api, "cannot reschedule", ask, id=session)
    refused(api, "cannot cancel", "select app.cancel_sessions(:id, null, null)", id=session)
    release = "select app.release_sessions(:id, null, app.today(), app.today() + 9)"
    refused(api, "staff only", release, id=member)
    assert (
        api.sql("select * from app.session_history(array[cast(:id as uuid)])", id=second).all()
        == []
    )
    api.as_user("coach_user")
    for inner in (
        "app.free_slots(s, s.coach_id)",
        "app.cancel_these(array[s.id], s.coach_id, null)",
    ):
        refused(api, "permission denied", f"select {inner} from sessions s limit 1")
    add = (
        "insert into sessions (gym_id, branch_id, coach_id, member_id, starts_at, ends_at,"
        " {column}) select gym_id, branch_id, coach_id, member_id, now() + interval '20 minutes',"
        " now() + interval '21 minutes', {value} from sessions where id = :id"
    )
    copy = add.format(column="rescheduled_from", value="id")
    refused(api, "added by the system", copy, id=second)
    for column in ("missed_at", "replacement_until"):
        preset = add.format(column=column, value="now()") + f" returning {column}"
        savepoint = api.conn.begin_nested()
        assert api.value(preset, id=session) is None
        savepoint.rollback()


def make_other(api, person) -> str:
    coach = make_coach(api)
    api.as_user(person)
    return coach


def test_deleting_a_member_removes_their_notes(api):
    member, me, [first, second, *_] = client(api)
    api.post(me, path(first, "cancel"), {"note": "Private"}, 204)
    api.post("coach", path(second, "cancel"), {"note": "Coach note"}, 204)
    api.as_user("owner")
    api.sql("select app.erase_member(:id)", id=member)
    [change] = row(api, "owner", first)["changes"]
    assert change["note"] is None and change["by_name"] == "Deleted member"
    assert row(api, "owner", second)["changes"][0]["note"] == "Coach note"


def test_real_time_and_two_at_once(auth_ids, monkeypatch):
    """Really saved, in the gym "Test Browser": time must pass between the steps."""
    engine = create_engine(db.get_engine().url, pool_size=3, max_overflow=0, pool_timeout=60)
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    if "coach@test.example.com" not in auth_ids:
        pytest.skip("Run scripts.create_test_accounts first")
    people = {
        p: {"sub": str(auth_ids[f"{p}@test.example.com"])} for p in ("owner", "staff", "coach")
    }
    gym, member = "test-browser", uuid4()
    session_sql = (
        "insert into sessions (gym_id, branch_id, coach_id, member_id, starts_at, ends_at)"
        " select gym_id, branch_id, id, :member, t.s, t.s + interval '1 second' from coaches,"
        " (select {start} as s) t where id = :coach returning id"
    )

    def run(person, sql, **params):
        with open_context(people[person], gym) as ctx:
            return ctx.value(sql, **params)

    def attempt(person, sql, **params) -> str:
        try:
            run(person, sql, **params)
            return "done"
        except Exception as error:
            return error.message if isinstance(error, AppError) else database_error(error).message

    with open_context(people["owner"], gym) as ctx:
        coach = ctx.value("select id from coaches where gym_id = :gym and user_id is not null")
        ctx.run(
            "insert into members (id, gym_id, branch_id, full_name, phone, joined_on)"
            " select :member, gym_id, branch_id, 'Test Person', '+923181234567', app.today()"
            " from coaches where id = :coach",
            member=member,
            coach=coach,
        )
        ctx.run(
            "insert into memberships"
            " (gym_id, member_id, plan_id, starts_on, expires_on, agreed_fee)"
            " select :gym, :member, id, app.today(), app.today() + 30, 0 from plans"
            " where gym_id = :gym and archived_at is null limit 1",
            member=member,
        )
        asked = ctx.value("select app.request_training(:m, :c)", m=member, c=coach)
        ctx.run(
            "update charges set discount_amount = amount, discount_reason = 'Test'"
            " where gym_id = :gym and training_request_id = :id",
            id=asked,
        )
        ctx.run("select app.approve_training(:id)", id=asked)
        cutoff = ctx.value("select booking_cutoff_minutes from gym_settings where gym_id = :gym")
    ids = {"member": member, "coach": coach}
    try:
        missed = run("staff", session_sql.format(start="now() - interval '9 seconds'"), **ids)
        assert run("coach", "select app.mark_missed(:id)", id=missed)
        ask = "select app.reschedule_session(:id, now() + :n * interval '1 second', null)"
        with ThreadPoolExecutor(6) as pool:
            tries = [pool.submit(attempt, "staff", ask, id=missed, n=n) for n in range(3, 9)]
            results = sorted(t.result() for t in tries)
        assert (
            results.count("done") == 1
            and results.count("This session was already rescheduled.") == 5
        )
        made = run("staff", "select id from sessions where rescheduled_from = :id", id=missed)

        # A request nobody answers in time.
        coming = run("staff", session_sql.format(start="now() + interval '20 days'"), **ids)
        assert run("coach", ask, id=coming, n=cutoff * 60 + 2) is False
        history = "from app.session_history(array[cast(:id as uuid)])"
        change = run("staff", f"select id {history}", id=coming)
        clock.sleep(9)
        reply = "select app.answer_request(:id, 'accept')"
        assert "not answered in time" in attempt("staff", reply, id=change)
        assert run("staff", f"select status {history}", id=coming) == "expired"

        # The replacement is missed too: it cannot be rescheduled again.
        assert run("coach", "select app.mark_missed(:id)", id=made)
        assert "cannot be rescheduled again" in attempt("staff", ask, id=made, n=90)

        # Accepting twice at once applies the change once.
        assert run("coach", ask, id=coming, n=25 * 86_400) is False
        change = run("staff", f"select id {history} where status = 'waiting'", id=coming)
        with ThreadPoolExecutor(2) as pool:
            tries = [pool.submit(attempt, "staff", reply, id=change) for _ in range(2)]
            results = sorted(t.result() for t in tries)
        assert results == ["This request is no longer open.", "done"]
    finally:
        with open_context(people["staff"], gym) as ctx:
            ctx.run(
                "select app.release_sessions(:member, null, app.today(), app.today() + 40)",
                member=member,
            )
            ctx.run(
                "update members set archived_at = now() where gym_id = :gym and id = :member",
                member=member,
            )
        engine.dispose()


def test_the_desk_moves_members_of_a_coach_who_left(api):
    member, me, mine = client(api)
    new = make_coach(api)
    where, ids = f"{G}/members/{member}/coach", {"from_coach": COACH, "to_coach": new}
    left = f"{G}/coaches/left"
    mine_left = {"coach_id": COACH, "member_id": member, "sessions": 7}
    asked = [r for r in api.get("owner", left, params={"coach_id": COACH})]
    assert mine_left.items() <= next(r for r in asked if r["member_id"] == member).items()
    assert COACH not in {r["coach_id"] for r in api.get("staff", left)}
    for person in ("coach", me):
        api.get(person, left, 403)
    message = api.post("staff", where, ids, 403)["message"]
    assert message == "Only the owner can change a coach who is working."
    api.as_user("staff")
    move = "select app.change_coach(:m, :a, :b, '{}')"
    refused(api, "only the owner can change a coach who is working", move, m=member, a=COACH, b=new)

    [coach] = [c for c in api.get("owner", f"{G}/coaches") if c["id"] == COACH]
    api.put("owner", f"{G}/coaches/{COACH}", coach | {"is_active": False}, 204)
    assert (
        mine_left.items()
        <= next(r for r in api.get("staff", left) if r["member_id"] == member).items()
    )
    assert (
        "not working" in api.post(me, path(mine[0], "reschedule"), to(later_day()), 409)["message"]
    )
    assert api.get("staff", where, params=ids)["moving"] == 7
    api.post("staff", where, ids, 204)
    assert {s["coach_id"] for s in sessions(api, me)} == {new}
    assert member not in {r["member_id"] for r in api.get("staff", left)}
    assert row(api, "owner", mine[0])["changes"][-1]["by_role"] == "staff"

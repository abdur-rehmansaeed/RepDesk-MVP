"""A coach marks an ended session as missed. It is then rescheduled once in total."""

from datetime import date, datetime, timedelta

import pytest

from app.core.values import at, last_day, today
from app.modules.booking import router as booking
from tests.api.test_booking import (
    WEEK,
    G,
    approve,
    balance,
    book,
    make_coach,
    make_member,
    pay,
    request,
    sessions,
    slot,
    tomorrow,
    without_approvals,
)
from tests.api.test_training import COACH, login_of, own_client

# Just after midnight these minutes are shorter, so that the session is always one of today.
MINUTE = (
    "least(interval '1 minute', (now() - app.today()::timestamp at time zone 'Asia/Karachi') / 8)"
)
PAST = (
    "insert into sessions (gym_id, branch_id, coach_id, member_id, series_id, starts_at, ends_at)"
    " select gym_id, branch_id, id, :member, :series, now() - (:ago + 1) * t.minute,"
    f" now() - :ago * t.minute from coaches, (select {MINUTE} as minute) t"
    " where id = :coach returning id"
)


def ended(api, member: str, ago: int = 1, series=None) -> str:
    """A one-minute session with the demo coach that ended this many minutes ago."""
    api.as_user("staff")
    return str(api.value(PAST, member=member, coach=COACH, ago=ago, series=series))


def seen(api, person, session) -> dict:
    params = {"start": str(today() - timedelta(days=1)), "days": 31}
    return next(s for s in api.get(person, f"{G}/sessions", params=params) if s["id"] == session)


def path(session, action) -> str:
    return f"{G}/sessions/{session}/{action}"


def answer(api, person, session, value="accept", expect=204):
    """Answers the open request of a session."""
    params = {"start": str(today() - timedelta(days=1)), "days": 31, "show": "history"}
    rows = api.get("owner", f"{G}/sessions", params=params)
    changes = next(s for s in rows if s["id"] == session)["changes"]
    [request_id] = [c["id"] for c in changes if c["status"] == "waiting"]
    return api.post(person, f"{G}/session-requests/{request_id}", {"answer": value}, expect)


def to(day: date, hour=12, **more) -> dict:
    return more | {"starts_at": at(day, booking.time(hour)).isoformat()}


def test_only_the_coach_marks_and_only_after_the_end(api):
    member = own_client(api)
    approve(api, COACH, member)
    me = login_of(api, member)
    book(api, "staff", **slot(COACH, member))
    session = ended(api, member)
    coming = sessions(api, "coach", coach=COACH)[-1]["id"]
    api.post("coach", path(coming, "missed"), expect=409)
    for person in ("owner", "staff", me):
        api.post(person, path(session, "missed"), expect=403)
        assert seen(api, person, session)["missed_at"] is None
    refusal = api.post("coach", path(session, "reschedule"), to(tomorrow()), 409)
    assert "marked as missed" in refusal["message"]
    api.post("coach", path(session, "missed"), expect=204)
    api.post("coach", path(session, "missed"), expect=204)  # a second tap changes nothing
    for person in ("owner", "staff", "coach", me):
        row = seen(api, person, session)
        assert row["missed_at"] and not row["conducted_at"]
        assert row["reschedule_until"]
    assert "already" in api.post("coach", path(session, "conducted"), expect=409)["message"]

    other = ended(api, member, 3)
    api.post("coach", path(other, "conducted"), expect=204)
    assert "already" in api.post("coach", path(other, "missed"), expect=409)["message"]

    second = make_coach(api)
    approve(api, second, member)
    book(api, "staff", **slot(second, member, start_time="16:00"))
    theirs = sessions(api, coach=second)[0]["id"]
    api.post("coach", path(theirs, "missed"), expect=404)


@pytest.mark.parametrize("who", ["coach", "member", "owner", "staff"])
def test_rescheduling_once_within_the_approved_month(api, who):
    member = own_client(api)
    approve(api, COACH, member)
    me = login_of(api, member)
    person = me if who == "member" else who
    book(api, "staff", **slot(COACH, member))  # at 10:00 on the next seven days
    session = ended(api, member)
    api.post("coach", path(session, "missed"), expect=204)
    month_end = last_day(today(), 1, "month")
    assert seen(api, person, session)["reschedule_until"] == str(month_end)

    day = tomorrow() + timedelta(days=1)
    move = path(session, "reschedule")
    for body, because in (
        (to(day, 10), "already booked"),
        (to(day, 18), "does not work"),
        (to(today() - timedelta(days=1)), "has passed"),
        (to(month_end + timedelta(days=1)), "only be rescheduled until"),
    ):
        assert because in api.post(person, move, body, 409)["message"]
    api.post(person, move, {"starts_at": f"{day}T12:00:00"}, 422)
    before = balance(api, member)
    at_once = who in ("owner", "staff")
    assert api.post(person, move, to(day))["applied"] == at_once
    if not at_once:
        assert seen(api, person, session)["moved_to"] is None
        answer(api, me if who == "coach" else "coach", session)
    made = next(s["id"] for s in sessions(api) if s["replaces"] and s["member_id"] == member)
    assert balance(api, member) == before
    old, new = seen(api, person, session), seen(api, person, made)
    assert old["missed_at"] and old["moved_to"] == new["starts_at"]
    assert new["replaces"] == old["starts_at"] and new["status"] == "booked"
    assert datetime.fromisoformat(new["starts_at"]) == at(day, booking.time(12))
    assert old["reschedule_until"] is None
    assert "already rescheduled" in api.post("coach", move, to(day, 14), 409)["message"]


def test_a_stranger_cannot_reschedule(api):
    member = own_client(api)
    approve(api, COACH, member)
    session = ended(api, member)
    api.post("coach", path(session, "missed"), expect=204)
    stranger = login_of(api, make_member(api))
    api.post(stranger, path(session, "reschedule"), to(tomorrow()), 404)
    api.post("coach_b", path(session, "reschedule"), to(tomorrow()), 403)
    api.post("coach_b", f"/gyms/lahore-fitness/sessions/{session}/reschedule", to(tomorrow()), 404)


def test_an_older_booking_has_its_own_limit(api):
    own_client(api)
    member = make_member(api, includes_pt=True)
    last = tomorrow() + timedelta(days=9)
    with without_approvals(api):
        made = book(api, "staff", **slot(COACH, member, ends_on=str(last)))["id"]
        older = ended(api, member, series=made)
    api.post("coach", path(older, "missed"), expect=204)
    assert seen(api, "coach", older)["reschedule_until"] == str(last)
    late = api.post("staff", path(older, "reschedule"), to(last + timedelta(days=1)), 409)
    assert "only be rescheduled until" in late["message"]
    api.post("staff", path(older, "reschedule"), to(last))


def test_frozen_days_and_a_voided_payment(api):
    member = own_client(api)
    made = request(api, COACH, member)["id"]
    payment = pay(api, member, balance(api, member))
    api.post("owner", f"{G}/training-requests/{made}/approve", expect=204)
    session = ended(api, member)
    api.post("coach", path(session, "missed"), expect=204)
    move = path(session, "reschedule")
    day = today() + timedelta(days=5)
    membership = api.get("staff", f"{G}/members/{member}")["current_membership_id"]
    freeze = {"starts_on": str(day), "ends_on": str(day)}
    api.post("staff", f"{G}/memberships/{membership}/freeze", freeze, 201)
    assert "frozen" in api.post("coach", move, to(day), 409)["message"]
    api.post("owner", f"{G}/payments/{payment}/void", {"reason": "Wrong member"}, 204)
    free = to(day + timedelta(days=1))
    assert "not fully paid" in api.post("coach", move, free, 409)["message"]
    pay(api, member, balance(api, member))
    assert not api.post("coach", move, free)["applied"]
    answer(api, "staff", session)  # the member has no login


@pytest.mark.parametrize("who", ["owner", "staff"])
def test_an_owner_or_staff_member_who_coaches_finishes_their_sessions(api, who):
    user = api.get(who, "/auth/me")["user_id"]
    profile = {"user_id": user, "display_name": "Test Desk Coach", "coach_type": "both"}
    own = api.post("owner", f"{G}/coaches", profile, 201)["id"]
    hours = {"hours": [{"weekday": d, "start_time": "09:00", "end_time": "17:00"} for d in WEEK]}
    api.put(who, f"{G}/coaches/{own}/week", hours, 204)
    member = make_member(api)
    approve(api, own, member)
    me = login_of(api, member)
    book(api, "staff", **slot(own, member))

    def add(ago) -> str:
        api.as_user("staff")
        return str(api.value(PAST, member=member, coach=own, ago=ago, series=None))

    done, missed = add(1), add(3)
    other = "staff" if who == "owner" else "owner"
    assert seen(api, who, done)["is_own"] and not seen(api, other, done)["is_own"]
    refused = api.post(other, path(done, "conducted"), expect=403)
    assert refused["message"] == "Only the coach of this session can mark it."
    api.post("coach", path(done, "conducted"), expect=404)
    api.post(who, path(done, "conducted"), expect=204)
    api.post(who, path(missed, "missed"), expect=204)
    assert seen(api, me, done)["conducted_at"] and seen(api, me, missed)["missed_at"]
    # The member asks for a new time. Their coach can answer, and someone else at the desk cannot.
    coming = sessions(api, me)[-1]["id"]
    api.post(me, path(coming, "reschedule"), to(tomorrow() + timedelta(days=10)))
    answer(api, other, coming, expect=403)
    answer(api, who, coming)
    assert seen(api, me, coming)["starts_at"].startswith(str(tomorrow() + timedelta(days=10)))
    # Once the profile is switched off, they are only the desk again.
    late = add(5)
    api.put("owner", f"{G}/coaches/{own}", profile | {"is_active": False}, 204)
    api.post(who, path(late, "conducted"), expect=403)

"""Personal training needs payment and the owner's approval before anything can be booked."""

from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError

from app.core.values import at, last_day, today
from app.modules.booking import router as booking
from tests.api.test_booking import (
    TOMORROW,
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
    without_approvals,
)
from tests.seed import GYM_A, GYM_B, SLUG_B, seed_id

R = f"{G}/training-requests"
GYM = seed_id(f"{GYM_A}:gym")
COACH = str(seed_id(f"{GYM_A}:coach"))
MEMBER = str(seed_id(f"{GYM_A}:member"))


def seen(api, person, made) -> dict | None:
    return next((r for r in api.get(person, R) if r["id"] == made), None)


def refused(api, because: str, sql: str, **params) -> None:
    """Direct SQL as the API's role must fail, for the expected reason."""
    savepoint = api.conn.begin_nested()
    with pytest.raises(DBAPIError) as error:
        api.sql(sql, **params)
    savepoint.rollback()
    assert because in str(error.value.orig)


def own_client(api) -> str:
    """The demo coach takes personal training every day, and has a new member approved."""
    api.as_user("owner")
    api.sql("update coaches set coach_type = 'both' where id = :id", id=COACH)
    api.sql(
        "update sessions set status = 'cancelled' where coach_id = :id and starts_at > now()",
        id=COACH,
    )
    days = [{"weekday": d, "start_time": "09:00", "end_time": "17:00"} for d in range(1, 8)]
    api.put("staff", f"{G}/coaches/{COACH}/week", {"hours": days}, 204)
    return make_member(api)


def login_of(api, member) -> str:
    made = api.post("staff", f"{G}/members/{member}/login")
    api.sql("select set_config('app.user_id', :u, true)", u=made["id"])
    api.sql(
        "update users set must_change_password = false, temp_password_expires_at = null"
        " where id = :id",
        id=made["id"],
    )
    return str(api.auth.logins[made["login"]])


def test_from_request_to_booking(api):
    member = own_client(api)
    me = login_of(api, member)
    fee = api.get("owner", f"{G}/coaches")
    fee = next(c["monthly_pt_fee"] for c in fee if c["id"] == COACH)

    def nobody_can_book():
        for person in (me, "staff", "owner"):
            answer = book(api, person, 409, **slot(COACH, member))
            assert "owner's approval" in answer["message"]
            api.post(person, f"{G}/booking/check", slot(COACH, member), 409)
        book(api, "coach", 404, **slot(COACH, member))  # not a client yet
        assert api.get(me, f"{G}/booking/options")["coaches"] == []

    nobody_can_book()
    made = request(api, COACH, None, me)["id"]
    assert balance(api, member) == fee
    request(api, COACH, None, me, 409)  # only one open request
    nobody_can_book()
    for person in (me, "owner", "staff", "coach"):
        row = seen(api, person, made)
        assert row["status"] == "waiting_payment"
        assert row["fee"] == (None if person == "coach" else fee)
    pay(api, member, fee - 1)
    assert "not fully paid" in api.post("owner", f"{R}/{made}/approve", expect=409)["message"]
    pay(api, member, 1)
    nobody_can_book()
    for person in (me, "coach"):
        assert seen(api, person, made)["status"] == "waiting_approval"
    for person in (me, "staff", "coach"):
        api.post(person, f"{R}/{made}/approve", expect=403)
        api.post(person, f"{R}/{made}/reject", {"reason": "No thanks"}, 403)

    api.post("owner", f"{R}/{made}/approve", expect=204)
    api.post("owner", f"{R}/{made}/approve", expect=409)
    row = seen(api, me, made)
    end = last_day(today(), 1, "month")
    assert (row["status"], row["starts_on"], row["ends_on"]) == ("approved", str(today()), str(end))
    assert member in {c["id"] for c in api.get("coach", f"{G}/clients") if c["can_book"]}
    [option] = api.get(me, f"{G}/booking/options")["coaches"]
    assert option["approved_until"] == str(end)

    first = {"starts_on": str(TOMORROW), "ends_on": str(TOMORROW)}
    final = {"starts_on": str(end), "ends_on": str(end)}
    book(api, me, **slot(COACH, **first))
    book(api, "coach", **slot(COACH, member, **final))
    after = str(end + timedelta(days=1))
    late = slot(COACH, member, starts_on=after, ends_on=after)
    across = slot(COACH, member, starts_on=str(end), ends_on=after)
    for person in (me, "coach", "staff"):
        assert "is approved for" in book(api, person, 409, **late)["message"]
        book(api, person, 409, **across)
    assert balance(api, member) == 0  # booking adds no further fee
    other = make_coach(api)
    book(api, me, 409, **slot(other, start_time="12:00"))


def test_the_database_refuses_direct_calls_too(api):
    api.as_user("owner")
    branch = api.value("select branch_id from coaches where id = :id", id=COACH)
    who = {"gym": GYM, "branch": branch, "coach": COACH, "member": MEMBER}
    series = (
        "insert into booking_series (gym_id, branch_id, coach_id, member_id, weekdays, start_time,"
        " session_minutes, starts_on, ends_on, fee_mode) values (:gym, :branch, :coach, :member,"
        " '{1}', '10:00', 60, app.today(), app.today() + 7, 'included')"
    )
    session = (
        "insert into sessions (gym_id, branch_id, coach_id, member_id, starts_at, ends_at)"
        " values (:gym, :branch, :coach, :member, now() + interval '9 days',"
        " now() + interval '9 days 1 hour')"
    )
    daily = session.replace("member_id,", "member_id, assignment_id,").replace(
        ":member,", ":member, (select id from trainer_assignments where member_id = :member),"
    )
    for person in ("member_user", "coach_user", "staff", "owner"):
        api.as_user(person)
        refused(api, "has not approved", series, **who)
        refused(api, "has not approved", session, **who)
        refused(api, "added by the system", daily, **who)
        refused(api, "permission denied", "select * from training_requests")
        refused(api, "permission denied", "update training_requests set status = 'approved'")
    coach, member = make_coach(api), make_member(api)
    made = request(api, coach, member)["id"]
    pay(api, member, 5000)
    for person in ("member_user", "coach_user", "staff"):
        api.as_user(person)
        refused(api, "only the owner", "select app.approve_training(:id)", id=made)
        refused(api, "only the owner", "select app.reject_training(:id, 'No')", id=made)
    for person in ("member_user", "coach_user"):
        api.as_user(person)
        ask = "select app.request_training(:member, :coach)"
        refused(api, "cannot request", ask, member=member, coach=coach)


def test_another_gym_cannot_see_or_decide(api):
    coach, member = make_coach(api), make_member(api)
    made = request(api, coach, member)["id"]
    pay(api, member, 5000)
    there = f"/gyms/{SLUG_B}/training-requests"
    for person in ("owner_b", "staff_b", "coach_b", "member_b"):
        assert made not in {r["id"] for r in api.get(person, there)}
    api.post("owner_b", f"{there}/{made}/approve", expect=404)
    api.post("owner_b", f"{there}/{made}/reject", {"reason": "No thanks"}, 404)
    api.post("owner_b", there, {"coach_id": coach, "member_id": member}, 404)
    api.post("owner_b", f"{R}/{made}/approve", expect=403)
    api.as_user("owner", GYM_B)
    refused(api, "was not found", "select app.approve_training(:id)", id=made)
    refused(api, "only an open request", "select app.reject_training(:id, 'No')", id=made)
    assert seen(api, "owner", made)["status"] == "waiting_approval"


def test_rejecting(api):
    coach, member = make_coach(api), make_member(api)
    first = request(api, coach, member)["id"]
    api.post("owner", f"{R}/{first}/reject", {"reason": " "}, 422)
    api.post("owner", f"{R}/{first}/reject", {"reason": "Coach is full"}, 204)
    row = seen(api, "staff", first)
    assert row["status"] == "rejected" and row["reject_reason"] == "Coach is full"
    assert balance(api, member) == 0
    api.post("owner", f"{R}/{first}/approve", expect=409)  # its fee is gone

    # Part paid: the money stays, so a new request would charge twice.
    second = request(api, coach, member)["id"]
    pay(api, member, 2000)
    api.post("owner", f"{R}/{second}/reject", {"reason": "Not now"}, 204)
    assert balance(api, member) == 3000
    assert "still approve" in request(api, coach, member, expect=409)["message"]
    book(api, "staff", 409, **slot(coach, member))
    api.post("owner", f"{R}/{second}/approve", expect=409)
    pay(api, member, 3000)
    api.post("owner", f"{R}/{second}/approve", expect=204)
    api.post("owner", f"{R}/{second}/reject", {"reason": "Too late"}, 409)
    book(api, "staff", **slot(coach, member))


def test_a_voided_payment_stops_new_bookings_only(api):
    coach, member = make_coach(api), make_member(api)
    made = request(api, coach, member)["id"]
    payment = pay(api, member, 5000)
    api.post("owner", f"{R}/{made}/approve", expect=204)
    book(api, "staff", **slot(coach, member))
    api.post("owner", f"{G}/payments/{payment}/void", {"reason": "Wrong member"}, 204)
    assert seen(api, "staff", made)["status"] == "waiting_payment"
    book(api, "staff", 409, **slot(coach, member, start_time="12:00"))
    assert len(sessions(api, coach=coach)) == 7
    pay(api, member, 5000)
    book(api, "staff", **slot(coach, member, start_time="12:00"))


def test_next_month_can_be_approved_early(api):
    coach, member = make_coach(api), make_member(api)
    first, second = (seen(api, "owner", approve(api, coach, member)) for _ in range(2))
    begins = date.fromisoformat(first["ends_on"]) + timedelta(days=1)
    assert second["starts_on"] == str(begins)
    assert second["ends_on"] == str(last_day(begins, 1, "month"))


def test_discounts_and_coaches_without_a_fee(api):
    member, free = make_member(api), make_coach(api, fee=0)
    made = request(api, free, member)["id"]
    assert seen(api, "staff", made)["status"] == "waiting_approval"
    made = request(api, make_coach(api), member)["id"]
    api.as_user("owner")
    charge = api.value("select id from charges where training_request_id = :id", id=made)
    body = {"amount": 5000, "reason": "Family"}
    api.post("owner", f"{G}/charges/{charge}/discount", body, 204)
    assert seen(api, "staff", made)["status"] == "waiting_approval"


def test_who_can_be_requested(api):
    member = make_member(api)
    api.post("coach", R, {"coach_id": COACH, "member_id": member}, 403)
    assert (
        "does not take" in request(api, make_coach(api, "general"), member, expect=409)["message"]
    )
    expired = make_member(api, starts=today() - timedelta(days=90))
    assert "expired" in request(api, make_coach(api), expired, expect=409)["message"]
    with without_approvals(api):
        included = make_member(api, includes_pt=True)
        message = request(api, make_coach(api), included, expect=409)["message"]
        assert "part of the plan" in message


def test_an_open_request_does_not_count_as_overdue(api):
    rules = api.get("owner", f"{G}/settings") | {"block_booking_when_overdue": True}
    api.put("owner", f"{G}/settings", rules, 204)
    member, coach = make_member(api), make_coach(api, fee=0)
    made = request(api, coach, member)["id"]
    api.as_user("staff")
    charge = (
        "insert into charges (gym_id, member_id, training_request_id, kind, amount, due_on)"
        " values (:gym, :member, :request, 'personal_training', 100, app.today() - 1)"
    )
    api.sql(charge, gym=GYM, member=member, request=made)
    options = f"{G}/booking/options?member_id={member}"
    assert api.get("staff", options)["refusal"] is None
    api.sql(charge, gym=GYM, member=member, request=None)
    assert "overdue" in api.get("staff", options)["refusal"]


def test_moving_and_cancelling_inside_the_approved_month(api):
    coach, second, member = make_coach(api), make_coach(api), make_member(api)
    approve(api, coach, member)
    approve(api, second, member)
    made = book(api, "staff", **slot(coach, member))["id"]
    [one, two, *_] = sessions(api, coach=coach)
    move = f"{G}/sessions/{one['id']}/move"
    noon = at(TOMORROW, booking.time(12)).isoformat()
    end = last_day(today(), 1, "month")
    after = at(end + timedelta(days=1), booking.time(12)).isoformat()
    for body in ({"coach_id": second, "starts_at": noon}, {"coach_id": coach, "starts_at": after}):
        assert "approved month" in api.post("staff", move, body, 409)["message"]
    api.post("staff", move, {"coach_id": coach, "starts_at": noon}, 204)
    api.post("staff", f"{G}/sessions/{two['id']}/cancel", expect=204)
    api.as_user("staff")
    refused(
        api,
        "cannot be booked again",
        "update sessions set status = 'booked' where id = :id",
        id=two["id"],
    )
    assert api.post("staff", f"{G}/bookings/{made}/cancel")["fee_cancelled"] is None
    assert sessions(api, coach=coach) == []
    book(api, "staff", **slot(coach, member, key=str(uuid4())))  # the month is still paid for

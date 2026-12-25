from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, text

from app.core import db
from app.core.errors import AppError, database_error
from app.core.tenancy import open_context
from app.core.values import at, today
from app.modules.booking import router as booking
from tests.seed import GYM_A, SLUG_A, SLUG_B, seed_id

G = f"/gyms/{SLUG_A}"
TOMORROW = today() + timedelta(days=1)
WEEK = [1, 2, 3, 4, 5, 6, 7]


def make_coach(api, coach_type="personal", fee=5000, hours=("09:00", "17:00")) -> str:
    """A new coach who works every day, so tests side by side never share one."""
    coach = str(uuid4())
    api.as_user("owner")
    api.sql(
        "insert into coaches (id, gym_id, branch_id, display_name, coach_type, monthly_pt_fee)"
        " select :id, id, (select id from branches where gym_id = gyms.id limit 1), 'Test Coach',"
        " :type, :fee from gyms where id = :gym",
        id=coach,
        type=coach_type,
        fee=fee,
        gym=seed_id(f"{GYM_A}:gym"),
    )
    days = [{"weekday": d, "start_time": hours[0], "end_time": hours[1]} for d in WEEK]
    api.put("staff", f"{G}/coaches/{coach}/week", {"hours": days}, 204)
    return coach


def make_member(api, pays=True, starts=None, **plan) -> str:
    """A member with a one-month plan from today."""
    member = api.member()
    body = {"name": f"Plan {uuid4()}", "duration_value": 1, "duration_unit": "month", "fee": 3000}
    plan_id = api.post("owner", f"{G}/plans", body | plan, 201)["id"]
    body = {"key": str(uuid4()), "plan_id": plan_id, "amount_received": 3000 if pays else 0}
    body["starts_on"] = str(starts or today())
    api.post("staff", f"{G}/members/{member}/memberships", body, 201)
    return member


def slot(coach, member=None, **changes) -> dict:
    body = {"key": str(uuid4()), "coach_id": coach, "member_id": member, "weekdays": WEEK}
    body |= {"start_time": "10:00", "starts_on": str(TOMORROW)}
    body |= {"ends_on": str(TOMORROW + timedelta(days=6))}
    return body | changes


def request(api, coach, member, person="staff", expect=201):
    body = {"coach_id": coach, "member_id": member}
    return api.post(person, f"{G}/training-requests", body, expect)


def pay(api, member, amount):
    body = {"key": str(uuid4()), "amount": amount}
    return api.post("staff", f"{G}/members/{member}/payments", body, 201)["payment_id"]


def approve(api, coach, member) -> str:
    """The whole way to one approved month: request, full payment, approval."""
    made = request(api, coach, member)["id"]
    if owed := balance(api, member):
        pay(api, member, owed)
    api.post("owner", f"{G}/training-requests/{made}/approve", expect=204)
    return made


@contextmanager
def without_approvals(api):
    """Sessions added in here carry no approval, like those from before approvals existed."""
    mode = "update gym_settings set pt_fee_mode = :mode where gym_id = :gym"
    api.as_user("owner")
    api.sql(mode, mode="included", gym=seed_id(f"{GYM_A}:gym"))
    yield
    api.as_user("owner")
    api.sql(mode, mode="separate", gym=seed_id(f"{GYM_A}:gym"))


def book(api, person, expect=201, **body):
    return api.post(person, f"{G}/booking", body, expect)


def sessions(api, person="staff", coach=None, **params) -> list[dict]:
    params |= {"start": str(today()), "days": 31} | ({"coach_id": coach} if coach else {})
    return api.get(person, f"{G}/sessions", params=params)


def balance(api, member) -> int:
    return api.get("staff", f"{G}/members/{member}")["balance"]


def test_booking_takes_every_day_and_adds_no_second_fee(api):
    coach, member = make_coach(api), make_member(api)
    approve(api, coach, member)
    body = slot(coach, member)
    checked = api.post("staff", f"{G}/booking/check", body)
    assert len(checked["days"]) == 7
    assert not any(day["problem"] for day in checked["days"])
    book(api, "staff", **body)
    book(api, "staff", **body)  # a retry
    assert len(sessions(api, coach=coach)) == 7
    assert balance(api, member) == 0


def test_clashes_are_listed_and_nothing_is_booked_until_they_are_dropped(api):
    coach = make_coach(api)
    first, member = make_member(api), make_member(api)
    approve(api, coach, first)
    approve(api, coach, member)
    book(api, "staff", **slot(coach, first, ends_on=str(TOMORROW)))
    body = slot(coach, member, start_time="10:30")
    days = api.post("staff", f"{G}/booking/check", body)["days"]
    assert [d["problem"] for d in days] == ["The coach is already booked"] + [None] * 6
    refused = book(api, "staff", 409, **body)
    assert refused["code"] == "clash"
    assert len(sessions(api, coach=coach)) == 1 and balance(api, member) == 0
    book(api, "staff", **body, skip=[str(TOMORROW)])
    assert len(sessions(api, coach=coach)) == 7


def test_only_working_hours_can_be_booked(api):
    coach, member = make_coach(api), make_member(api)
    approve(api, coach, member)
    for start in ("08:30", "16:30", "17:00"):
        refused = book(api, "staff", 409, **slot(coach, member, start_time=start))
        assert "does not work" in refused["message"]
    book(api, "staff", **slot(coach, member, start_time="16:00"))


def test_who_may_not_book(api):
    coach = make_coach(api)
    expired = make_member(api, starts=today() - timedelta(days=90))
    assert "expired" in book(api, "staff", 409, **slot(coach, expired))["message"]
    assert "no membership" in book(api, "staff", 409, **slot(coach, api.member()))["message"]
    member = make_member(api)
    late = str(TOMORROW + timedelta(days=60))
    long = slot(coach, member, ends_on=late)
    assert "one month" in book(api, "staff", 422, **long)["message"]
    after = slot(coach, member, starts_on=str(today() + timedelta(days=20)))
    after["ends_on"] = str(today() + timedelta(days=45))
    assert "Renew it first" in book(api, "staff", 409, **after)["message"]
    general = make_coach(api, "general")
    book(api, "staff", 409, **slot(general, member))
    book(api, "staff_b", 403, **slot(coach, member))
    api.post("staff_b", f"/gyms/{SLUG_B}/booking", slot(coach, member), 404)


def test_early_renewal_does_not_stop_bookings(api):
    coach, member = make_coach(api), make_member(api)
    plan = api.get("staff", f"{G}/members/{member}/renewal")["current_plan_id"]
    body = {"key": str(uuid4()), "plan_id": plan, "amount_received": 3000}
    api.post("staff", f"{G}/members/{member}/memberships", body, 201)
    approve(api, coach, member)
    book(api, "staff", **slot(coach, member))


def test_overdue_dues_and_included_plans(api):
    coach = make_coach(api)
    old = api.get("owner", f"{G}/settings")
    strict = old | {"block_booking_when_overdue": True, "pt_fee_mode": "included"}
    api.put("owner", f"{G}/settings", strict, 204)
    owes = make_member(api, pays=False, starts=today() - timedelta(days=3))
    assert "overdue" in book(api, "staff", 409, **slot(coach, owes))["message"]
    plain = make_member(api)
    assert "does not include" in book(api, "staff", 409, **slot(coach, plain))["message"]
    included = make_member(api, includes_pt=True)
    book(api, "staff", **slot(coach, included))
    assert balance(api, included) == 0


def test_cancelling_an_older_booking_cancels_an_unpaid_fee_only(api):
    """Bookings from before approvals have their own fee and keep the old rule."""
    coach = make_coach(api)
    for paid, left in ((0, 0), (1000, 4000)):
        member = make_member(api, includes_pt=True)
        with without_approvals(api):
            made = book(api, "staff", **slot(coach, member))["id"]
        api.as_user("staff")
        api.sql(
            "insert into charges (gym_id, member_id, booking_series_id, kind, amount, due_on)"
            " values (:gym, :member, :series, 'personal_training', 5000, app.today())",
            gym=seed_id(f"{GYM_A}:gym"),
            member=member,
            series=made,
        )
        if paid:
            pay(api, member, paid)
        answer = api.post("staff", f"{G}/bookings/{made}/cancel")
        assert answer["fee_cancelled"] == (not paid)
        assert balance(api, member) == left and sessions(api, coach=coach) == []


def test_member_books_for_themselves_and_is_held_to_the_limit(api):
    coach, other = make_coach(api), make_member(api)
    member = make_member(api)
    login = api.post("staff", f"{G}/members/{member}/login")
    me = str(api.auth.logins[login["login"]])
    api.sql("select set_config('app.user_id', :u, true)", u=login["id"])
    api.sql(
        "update users set must_change_password = false, temp_password_expires_at = null"
        " where id = :id",
        id=login["id"],
    )
    approve(api, coach, member)
    approve(api, coach, other)
    made = book(api, me, **slot(coach, other))  # the other member's id is ignored
    mine = sessions(api, me)
    assert len(mine) == 7 and {s["member_id"] for s in mine} == {member}
    assert api.get(me, f"{G}/booking/options")["refusal"] is None

    settings = api.get("owner", f"{G}/settings") | {"booking_cutoff_minutes": 2880}
    api.put("owner", f"{G}/settings", settings, 204)
    first = f"{G}/sessions/{mine[0]['id']}/cancel"
    assert "too late" in api.post(me, first, expect=409)["message"]
    api.post("staff", first, expect=204)
    api.post(me, f"{G}/sessions/{mine[-1]['id']}/cancel", expect=204)
    assert len(sessions(api, me)) == 5

    theirs = book(api, "staff", **slot(coach, other, start_time="12:00"))
    api.post(me, f"{G}/bookings/{theirs['id']}/cancel", expect=404)
    api.post(me, f"{G}/bookings/{made['id']}/cancel")

    # Tomorrow is too close to cancel, so that session stays. The fee belongs to the month.
    soon = slot(coach, start_time="15:00", ends_on=str(TOMORROW))
    late = book(api, me, **soon)["id"]
    assert api.post(me, f"{G}/bookings/{late}/cancel")["fee_cancelled"] is None
    left = [s for s in sessions(api, me) if s["series_id"] == late]
    assert len(left) == 1 and balance(api, member) == 0


def test_coach_sees_and_books_only_their_own_clients(api):
    other_coach, client = make_coach(api), make_member(api)
    approve(api, other_coach, client)
    book(api, "staff", **slot(other_coach, client))
    mine = {s["coach_id"] for s in sessions(api, "coach")}
    me = str(seed_id(f"{GYM_A}:coach"))
    assert mine <= {me}
    assert client not in {c["id"] for c in api.get("coach", f"{G}/clients")}
    assert sessions(api, "coach", coach=other_coach) == []
    api.get("coach", f"{G}/coaches/{other_coach}/week", 404)
    api.put("coach", f"{G}/coaches/{other_coach}/week", {"hours": []}, 404)
    book(api, "coach", 404, **slot(other_coach, client))
    api.as_user("owner")
    api.sql("update coaches set coach_type = 'both' where id = :id", id=me)
    book(api, "coach", 404, **slot(me, client))  # not a client yet
    theirs = sessions(api, coach=other_coach)[0]["id"]
    api.post("coach", f"{G}/sessions/{theirs}/cancel", expect=404)


LONG_AGO = 400 * 24 * 60


def demo_session(api, minutes_ago: int) -> str:
    """A one-hour session of the demo coach and member that started this long ago."""
    api.as_user("owner")
    # Make room among the real sessions of today. Rolled back like everything else.
    api.sql(
        "update sessions set status = 'cancelled'"
        " where ends_at > now() and starts_at < now() + interval '1 day'"
    )
    with without_approvals(api):
        made = api.value(
            "insert into sessions (gym_id, branch_id, coach_id, member_id, starts_at, ends_at)"
            " select c.gym_id, c.branch_id, c.id, :member, t.starts, t.starts + interval '1 hour'"
            " from coaches c, (select now() - :ago * interval '1 minute' as starts) t"
            " where c.id = :coach returning id",
            member=seed_id(f"{GYM_A}:member"),
            ago=minutes_ago,
            coach=seed_id(f"{GYM_A}:coach"),
        )
    return str(made)


def test_a_coach_marks_an_ended_session_as_conducted_and_everyone_sees_it(api):
    session = demo_session(api, LONG_AGO)
    path = f"{G}/sessions/{session}/conducted"
    dates = {"start": str(today() - timedelta(days=401)), "days": 3}

    def seen(person):
        found = api.get(person, f"{G}/sessions", params=dates)
        return next(s for s in found if s["id"] == session)

    assert seen("coach")["conducted_at"] is None
    for person in ("owner", "staff", "member"):
        api.post(person, path, expect=403)
    api.post("coach", path, expect=204)
    marked = seen("coach")
    assert marked["conducted_at"] and marked["status"] == "completed"
    api.post("coach", path, expect=204)  # a second tap changes nothing
    for person in ("owner", "staff", "coach", "member"):
        assert seen(person)["conducted_at"] == marked["conducted_at"]


def test_only_an_ended_session_of_your_own_can_be_marked(api):
    for started in (-60, 30):  # in an hour, and running now
        session = demo_session(api, started)
        refused = api.post("coach", f"{G}/sessions/{session}/conducted", expect=409)
        assert "has ended" in refused["message"]
    cancelled = demo_session(api, LONG_AGO)
    api.sql("update sessions set status = 'cancelled' where id = :id", id=cancelled)
    api.post("coach", f"{G}/sessions/{cancelled}/conducted", expect=409)
    other = make_coach(api)
    client = make_member(api)
    approve(api, other, client)
    book(api, "staff", **slot(other, client))
    theirs = sessions(api, coach=other)[0]["id"]
    api.post("coach", f"{G}/sessions/{theirs}/conducted", expect=404)


def test_the_days_a_member_can_choose_follow_the_coachs_hours(api):
    coach, member = make_coach(api), make_member(api)
    approve(api, coach, member)

    def days_open(*weekdays):
        hours = [{"weekday": d, "start_time": "09:00", "end_time": "17:00"} for d in weekdays]
        api.put("staff", f"{G}/coaches/{coach}/week", {"hours": hours}, 204)
        params = {"member_id": member}
        coaches = api.get("staff", f"{G}/booking/options", params=params)["coaches"]
        return [h["weekday"] for c in coaches if c["id"] == coach for h in c["hours"]]

    assert days_open(1) == [1]
    assert days_open(1, 3, 5) == [1, 3, 5]
    book(api, "staff", **slot(coach, member, weekdays=[1, 3, 5]))
    assert len(sessions(api, coach=coach)) == 3


def test_time_off_lists_booked_sessions_which_can_be_moved(api):
    """An older booking, so it can still move to another coach."""
    coach, second = make_coach(api), make_coach(api)
    with without_approvals(api):
        book(api, "staff", **slot(coach, make_member(api, includes_pt=True)))
    day = {"starts_at": at(TOMORROW, booking.time()).isoformat()}
    day["ends_at"] = at(TOMORROW + timedelta(days=1), booking.time()).isoformat()
    [hit] = api.post("staff", f"{G}/coaches/{coach}/time-off", day, 201)
    move = f"{G}/sessions/{hit['id']}/move"
    noon = at(TOMORROW, booking.time(12)).isoformat()
    refused = api.post("staff", move, {"coach_id": coach, "starts_at": noon}, 409)
    assert "day off" in refused["message"]
    api.post("staff", move, {"coach_id": second, "starts_at": noon}, 204)
    assert [s["id"] for s in sessions(api, coach=second)] == [hit["id"]]
    off = api.get("staff", f"{G}/coaches/{coach}/week")["time_off"]
    api.call("DELETE", "staff", f"{G}/coaches/{coach}/time-off/{off[0]['id']}", 204)


def test_assigned_trainer_holds_the_slot_every_day(api):
    coach, member = make_coach(api, "general"), make_member(api)
    body = {"coach_id": coach, "member_id": member, "start_time": "10:00"}
    body["starts_on"] = str(TOMORROW)
    days = api.post("staff", f"{G}/assignments", body, 201)["days"]
    assert days == 30 and len(sessions(api, coach=coach)) == 30
    assert balance(api, member) == 0
    api.post("staff", f"{G}/assignments", body, 409)
    # A cancelled day stays free when the calendar is filled again.
    api.post("staff", f"{G}/sessions/{sessions(api, coach=coach)[0]['id']}/cancel", expect=204)
    [mine] = [a for a in api.get("staff", f"{G}/assignments") if a["member_id"] == member]
    api.as_user("staff")
    assert api.value("select app.fill_assignments(:id)", id=mine["id"]) == 0
    api.post("staff", f"{G}/assignments/{mine['id']}/end", expect=204)
    assert sessions(api, coach=coach) == []
    night = body | {"start_time": "20:00"}
    api.post("staff", f"{G}/assignments", night, 409)


def test_worker_can_run_its_calendar_jobs(worker):
    worker.execute(text("select app.tidy_sessions(), app.fill_assignments()"))
    assert worker.execute(text("select app.tidy_sessions()")).scalar() == 0


def test_100_people_at_once_get_one_booking(auth_ids, monkeypatch):
    """Really saved, in the gym "Test Messages", and cancelled afterwards."""
    # Few connections, because other tests run at the same time.
    engine = create_engine(db.get_engine().url, pool_size=4, max_overflow=0, pool_timeout=120)
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    login = auth_ids.get("messages-owner@test.example.com")
    if not login:
        pytest.skip("Run scripts.create_test_accounts first")
    token, coach = {"sub": str(login)}, str(uuid4())
    members = [str(uuid4()) for _ in range(100)]
    with open_context(token, "test-messages") as ctx:
        branch = ctx.value("select id from branches where gym_id = :gym")
        plan = ctx.value("select id from plans where gym_id = :gym")
        ctx.run(
            "insert into coaches (id, gym_id, branch_id, display_name, coach_type, monthly_pt_fee)"
            " values (:id, :gym, :branch, 'Test Coach', 'personal', 0)",
            id=coach,
            branch=branch,
        )
        ctx.run(
            "insert into coach_availability"
            " (gym_id, branch_id, coach_id, weekday, start_time, end_time)"
            " select :gym, :branch, :id, d, '09:00', '17:00' from generate_series(1, 7) d",
            id=coach,
            branch=branch,
        )
        ids = "from unnest(cast(:ids as uuid[])) i"
        ctx.run(
            "insert into members (id, gym_id, branch_id, full_name, phone, joined_on)"
            " select i, :gym, :branch, 'Test Person', '+923181234567', app.today() " + ids,
            ids=members,
            branch=branch,
        )
        ctx.run(
            "insert into memberships"
            " (gym_id, member_id, plan_id, starts_on, expires_on, agreed_fee)"
            " select :gym, i, :plan, app.today(), app.today() + 30, 0 " + ids,
            ids=members,
            plan=plan,
        )
        # A coach without a fee: nothing to pay, so the owner can approve at once.
        ctx.run("select app.request_training(i, :coach) " + ids, ids=members, coach=coach)
        ctx.run(
            "select app.approve_training(id) from app.training_list() where coach_id = :coach",
            coach=coach,
        )

    def attempt(member: str) -> int:
        body = booking.NewBooking(**slot(coach, member, ends_on=str(TOMORROW)))
        try:
            with open_context(token, "test-messages") as ctx:
                booking.book(ctx, body)
            return 201
        except AppError as error:
            return error.status
        except Exception as error:
            return database_error(error).status

    try:
        with ThreadPoolExecutor(100) as pool:
            results = list(pool.map(attempt, members))
    finally:
        booked = clean_up(token, coach, members)
        engine.dispose()
    assert results.count(201) == 1 and results.count(409) == 99
    assert len(booked) == 1


def clean_up(token, coach, members) -> list[dict]:
    with open_context(token, "test-messages") as ctx:
        booked = ctx.all("select id, series_id from sessions where coach_id = :id", id=coach)
        for session in booked:
            booking.cancel_booking(ctx, session["series_id"])
        ctx.run("update coaches set is_active = false where gym_id = :gym and id = :id", id=coach)
        ctx.run(
            "update members set archived_at = now() where gym_id = :gym and id = any(:ids)",
            ids=[UUID(member) for member in members],
        )
    return booked

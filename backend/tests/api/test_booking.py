from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.core import db
from app.core.errors import AppError, database_error
from app.core.tenancy import open_context
from app.core.values import at, today
from app.modules.booking import router as booking
from tests.seed import GYM_A, SLUG_A, SLUG_B, seed_id

G = f"/gyms/{SLUG_A}"


def tomorrow():
    """Worked out when it is needed, so a run may pass midnight."""
    return today() + timedelta(days=1)


WEEK = [1, 2, 3, 4, 5, 6, 7]


def make_coach(api, coach_type="personal", fee=5000, hours=("09:00", "17:00")) -> str:
    """A new coach who works every day, so tests side by side never share one."""
    coach, user, gym = str(uuid4()), str(uuid4()), seed_id(f"{GYM_A}:gym")
    api.as_user("owner")
    api.sql(
        "insert into users (id, full_name, email) values (:id, 'Test Coach', :email)",
        id=user,
        email=f"{user}@example.com",
    )
    api.sql(
        "insert into gym_users (gym_id, user_id, role) values (:gym, :id, 'coach')",
        gym=gym,
        id=user,
    )
    api.sql(
        "insert into coaches (id, gym_id, branch_id, user_id, display_name, coach_type,"
        " monthly_pt_fee) select :id, id, (select id from branches where gym_id = gyms.id limit 1),"
        " :user, 'Test Coach', :type, :fee from gyms where id = :gym",
        id=coach,
        user=user,
        type=coach_type,
        fee=fee,
        gym=gym,
    )
    set_hours(api, coach, WEEK, *hours)
    return coach


def set_hours(api, coach, weekdays, start="09:00", end="17:00") -> None:
    """Only coaches set their hours. A test coach's login is switched on just for that."""
    login = "update gym_users set is_active = :on where user_id = :user"
    api.as_user("owner")
    user = api.value("select user_id from coaches where id = :id", id=coach)
    api.sql(login, on=True, user=user)
    api.sql("select set_config('app.user_id', :user, true)", user=str(user))
    api.sql("delete from coach_availability where coach_id = :id", id=coach)
    api.sql(
        "insert into coach_availability (gym_id, branch_id, coach_id, weekday, start_time,"
        " end_time) select gym_id, branch_id, id, unnest(cast(:days as integer[])),"
        " cast(:start as time), cast(:end as time) from coaches where id = :id",
        id=coach,
        days=list(weekdays),
        start=start,
        end=end,
    )
    api.as_user("owner")
    api.sql(login, on=False, user=user)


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
    body |= {"start_time": "10:00", "starts_on": str(tomorrow())}
    body |= {"ends_on": str(tomorrow() + timedelta(days=6))}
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


def test_the_list_shows_the_first_real_session(api):
    """A booking for Mondays that starts on a Friday has no session that Friday."""
    coach, member = make_coach(api), make_member(api)
    approve(api, coach, member)
    first = tomorrow() + timedelta(days=2)
    made = book(api, "staff", **slot(coach, member, weekdays=[first.isoweekday()]))["id"]
    [listed] = [b for b in api.get("staff", f"{G}/bookings") if b["id"] == made]
    assert listed["starts_on"] == str(tomorrow())
    assert datetime.fromisoformat(listed["first_session"]) == at(first, booking.time(10))
    assert [s["starts_at"] for s in sessions(api, coach=coach)] == [listed["first_session"]]


def test_clashes_are_listed_and_nothing_is_booked_until_they_are_dropped(api):
    coach = make_coach(api)
    first, member = make_member(api), make_member(api)
    approve(api, coach, first)
    approve(api, coach, member)
    book(api, "staff", **slot(coach, first, ends_on=str(tomorrow())))
    body = slot(coach, member, start_time="10:30")
    days = api.post("staff", f"{G}/booking/check", body)["days"]
    assert [d["problem"] for d in days] == ["The coach is already booked"] + [None] * 6
    refused = book(api, "staff", 409, **body)
    assert refused["code"] == "clash"
    assert len(sessions(api, coach=coach)) == 1 and balance(api, member) == 0
    book(api, "staff", **body, skip=[str(tomorrow())])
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
    late = str(tomorrow() + timedelta(days=60))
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
    soon = slot(coach, start_time="15:00", ends_on=str(tomorrow()))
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


def clear(api, where: str, **params) -> None:
    """Frees coming sessions. Direct updates are refused, so this uses the function for a freeze."""
    api.as_user("staff")
    api.sql(
        "select app.release_sessions(member_id, null, day, day) from (select distinct member_id,"
        " app.local_day(starts_at) as day from sessions where status = 'booked'"
        f" and starts_at > now() and {where}) d",
        **params,
    )


def demo_session(api, minutes_ago: int) -> str:
    """A one-hour session of the demo coach and member that started this long ago."""
    # Make room among the real sessions of today. Rolled back like everything else.
    clear(api, "starts_at < now() + interval '1 day'")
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
    cancelled = demo_session(api, -60)
    api.post("staff", f"{G}/sessions/{cancelled}/cancel", expect=204)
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
        set_hours(api, coach, weekdays)
        params = {"member_id": member}
        coaches = api.get("staff", f"{G}/booking/options", params=params)["coaches"]
        return [h["weekday"] for c in coaches if c["id"] == coach for h in c["hours"]]

    assert days_open(1) == [1]
    assert days_open(1, 3, 5) == [1, 3, 5]
    book(api, "staff", **slot(coach, member, weekdays=[1, 3, 5]))
    assert len(sessions(api, coach=coach)) == 3


def test_only_the_coach_sets_their_hours(api):
    mine, other = str(seed_id(f"{GYM_A}:coach")), make_coach(api)
    hours = {"hours": [{"weekday": 2, "start_time": "07:00", "end_time": "11:00"}]}
    week = f"{G}/coaches/{mine}/week"
    before = api.get("coach", week)["hours"]
    for person in ("owner", "staff"):
        assert not api.get(person, week)["can_edit"]
        assert "Only the coach" in api.put(person, week, hours, 403)["message"]
    api.put("member", week, hours, 403)
    api.put("coach", f"{G}/coaches/{other}/week", hours, 404)

    # Direct calls to the database, without the API's checks.
    add = (
        "insert into coach_availability (gym_id, branch_id, coach_id, weekday, start_time,"
        " end_time) values (:gym, :branch, :id, 2, '18:00', '19:00')"
    )
    gym, branch = seed_id(f"{GYM_A}:gym"), seed_id(f"{GYM_A}:branch")
    for person, coach in (
        ("owner", mine),
        ("staff", mine),
        ("member_user", mine),
        ("coach_user", other),
    ):
        api.as_user(person)
        savepoint = api.conn.begin_nested()
        with pytest.raises(DBAPIError, match="row-level security"):
            api.sql(add, gym=gym, branch=branch, id=coach)
        savepoint.rollback()
        for change in (
            "update coach_availability set end_time = '23:00' where coach_id = :id",
            "delete from coach_availability where coach_id = :id",
        ):
            assert api.sql(change, id=coach).rowcount == 0
    api.as_user("owner")
    savepoint = api.conn.begin_nested()
    with pytest.raises(DBAPIError, match="permission denied"):
        api.sql("update coaches set user_id = app.user_id() where id = :id", id=other)
    savepoint.rollback()
    assert api.get("staff", week)["hours"] == before

    assert api.get("coach", week)["can_edit"]
    api.put("coach", week, hours, 204)
    assert [h["weekday"] for h in api.get("owner", week)["hours"]] == [2]
    # Days off stay open to the coach, the owner and staff.
    off = {"starts_at": at(tomorrow(), booking.time()).isoformat()}
    off["ends_at"] = at(tomorrow() + timedelta(days=1), booking.time()).isoformat()
    for person in ("coach", "owner", "staff"):
        api.post(person, f"{G}/coaches/{mine}/time-off", off, 201)


def test_an_owner_who_also_coaches_sets_only_their_own_hours(api):
    me = api.get("owner", "/auth/me")["user_id"]
    body = {"user_id": me, "display_name": "Test Owner Coach", "coach_type": "both"}
    own = api.post("owner", f"{G}/coaches", body | {"monthly_pt_fee": 1000}, 201)["id"]
    hours = {"hours": [{"weekday": 3, "start_time": "07:00", "end_time": "11:00"}]}
    api.put("owner", f"{G}/coaches/{own}/week", hours, 204)
    assert api.get("owner", f"{G}/coaches/{own}/week")["can_edit"]
    api.put("staff", f"{G}/coaches/{own}/week", hours, 403)
    api.put("owner", f"{G}/coaches/{seed_id(f'{GYM_A}:coach')}/week", hours, 403)


def test_time_off_lists_booked_sessions_which_can_be_moved(api):
    coach = make_coach(api)
    with without_approvals(api):
        book(api, "staff", **slot(coach, make_member(api, includes_pt=True)))
    day = {"starts_at": at(tomorrow(), booking.time()).isoformat()}
    day["ends_at"] = at(tomorrow() + timedelta(days=1), booking.time()).isoformat()
    [hit] = api.post("staff", f"{G}/coaches/{coach}/time-off", day, 201)
    move = f"{G}/sessions/{hit['id']}/reschedule"
    refused = api.post("staff", move, {"starts_at": day["starts_at"][:11] + "12:00:00+05:00"}, 409)
    assert "day off" in refused["message"]
    noon = at(tomorrow() + timedelta(days=1), booking.time(12))
    assert api.post("staff", move, {"starts_at": noon.isoformat()})["applied"]
    [moved] = [s for s in sessions(api, coach=coach) if s["id"] == hit["id"]]
    assert datetime.fromisoformat(moved["starts_at"]) == noon
    off = api.get("staff", f"{G}/coaches/{coach}/week")["time_off"]
    api.call("DELETE", "staff", f"{G}/coaches/{coach}/time-off/{off[0]['id']}", 204)


def test_assigned_trainer_holds_the_slot_every_day(api):
    coach, member = make_coach(api, "general"), make_member(api)
    body = {"coach_id": coach, "member_id": member, "start_time": "10:00"}
    body["starts_on"] = str(tomorrow())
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
    token = {"sub": str(login)}
    members = [str(uuid4()) for _ in range(100)]
    with open_context(token, "test-messages") as ctx:
        branch = ctx.value("select id from branches where gym_id = :gym")
        plan = ctx.value("select id from plans where gym_id = :gym")
        # The owner is the coach here, because only coaches set their hours.
        coach = ctx.value(
            "insert into coaches"
            " (gym_id, branch_id, user_id, display_name, coach_type, monthly_pt_fee)"
            " values (:gym, :branch, :me, 'Test Coach', 'personal', 0)"
            " on conflict (gym_id, user_id) do update set is_active = true returning id",
            branch=branch,
            me=ctx.user_id,
        )
        ctx.run("delete from coach_availability where coach_id = :id", id=coach)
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
            "select app.approve_training(id) from app.training_list()"
            " where coach_id = :coach and status = 'waiting_approval'",
            coach=coach,
        )

    def attempt(member: str) -> int:
        body = booking.NewBooking(**slot(coach, member, ends_on=str(tomorrow())))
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
        ids = [UUID(member) for member in members]
        booked = ctx.all("select id, series_id from sessions where member_id = any(:ids)", ids=ids)
        for session in booked:
            booking.cancel_booking(ctx, session["series_id"])
        ctx.run("update coaches set is_active = false where gym_id = :gym and id = :id", id=coach)
        ctx.run(
            "update members set archived_at = now() where gym_id = :gym and id = any(:ids)",
            ids=ids,
        )
    return booked

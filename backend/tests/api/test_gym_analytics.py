"""The owner's analytics. Most of it uses January 2020, when the demo gym has no records of its own,
so every number can be worked out by hand."""

from datetime import date, datetime, time, timedelta
from uuid import uuid4

from app.core.values import TZ, at, today
from tests.api.test_booking import make_coach, without_approvals
from tests.api.test_check_ins import BRANCH, GYM, G, add_membership
from tests.api.test_training import COACH
from tests.seed import SLUG_B

JANUARY = {"start": "2020-01-01", "until": "2020-01-31"}  # it starts on a Wednesday


def january(day: int, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(2020, 1, day, hour, minute, tzinfo=TZ)


def analytics(api, person="owner", **params) -> dict:
    return api.get(person, f"{G}/analytics", params=params or JANUARY)


def visit(api, member, moment, kind=None) -> None:
    api.as_user("staff")
    api.sql(
        "insert into check_ins (gym_id, branch_id, member_id, checked_in_at, exercise_type)"
        f" values (:gym, {BRANCH}, :member, :at, :kind)",
        gym=GYM,
        member=member,
        at=moment,
        kind=kind,
    )


def cell(board, weekday, hour) -> dict:
    [found] = [h for h in board["hours"] if (h["weekday"], h["hour"]) == (weekday, hour)]
    return found


def test_only_the_owner_may_see_it(api):
    for person in ("staff", "coach", "member", "superadmin", "owner_b"):
        api.get(person, f"{G}/analytics", 403)


def test_visits_fall_in_the_right_hour_and_day_in_pakistan(api):
    member = api.member()
    visit(api, member, january(1, 0, 5), "cardio")  # still 31 December in London
    visit(api, member, january(1, 18), "strength")
    visit(api, member, january(8, 18, 59), "strength")
    visit(api, member, january(31, 23, 59))
    visit(api, member, january(31, 23, 59) + timedelta(minutes=1), "class")  # 1 February
    board = analytics(api)
    assert board["check_ins"] == 4 == sum(h["check_ins"] for h in board["hours"])
    assert board["recorded_since"] == "2020-01-01" and len(board["hours"]) == 7 * 24
    assert cell(board, 3, 0)["check_ins"] == 1
    assert cell(board, 3, 18)["check_ins"] == 2
    assert cell(board, 5, 23)["check_ins"] == 1
    assert board["exercises"] == [
        {"exercise_type": "strength", "check_ins": 2},
        {"exercise_type": "cardio", "check_ins": 1},
        {"exercise_type": None, "check_ins": 1},
    ]
    days = {d["weekday"]: d["days"] for d in board["weekdays"]}
    assert days == {1: 4, 2: 4, 3: 5, 4: 5, 5: 5, 6: 4, 7: 4}


def test_an_undone_check_in_is_not_counted(api):
    member = api.member()
    day = {"start": str(today()), "until": str(today())}
    before = analytics(api, **day)
    made = api.post(
        "staff", f"{G}/members/{member}/check-ins", {"key": str(uuid4()), "anyway": True}, 201
    )
    assert analytics(api, **day)["check_ins"] == before["check_ins"] + 1
    api.post("staff", f"{G}/check-ins/{made['id']}/undo")
    after = analytics(api, **day)
    assert after["check_ins"] == before["check_ins"] and after["exercises"] == before["exercises"]


def test_averages_only_use_days_since_the_first_check_in(api):
    visit(api, api.member(), january(27))
    recorded = {d["weekday"]: d["days_recorded"] for d in analytics(api)["weekdays"]}
    assert recorded == {1: 1, 2: 1, 3: 1, 4: 1, 5: 1, 6: 0, 7: 0}


def test_opening_hours_mark_the_open_hours(api):
    profile = api.get("owner", f"{G}/profile")
    del profile["has_logo"]
    hours = [
        {"day": 1, "opens": "06:00", "closes": "11:30"},
        {"day": 1, "opens": "17:00", "closes": "00:00"},
    ]
    api.put("owner", f"{G}/profile", profile | {"opening_hours": hours}, 204)
    board = analytics(api)
    opened = [h["hour"] for h in board["hours"] if h["is_open"] and h["weekday"] == 1]
    assert opened == [*range(6, 12), *range(17, 24)]
    assert not any(h["is_open"] for h in board["hours"] if h["weekday"] != 1)
    api.put("owner", f"{G}/profile", profile | {"opening_hours": []}, 204)
    assert {h["is_open"] for h in analytics(api)["hours"]} == {None}


def test_bookings_and_coach_time(api):
    member = api.member()

    def session(day, hour, status):
        api.as_user("staff")
        return api.value(
            "insert into sessions (gym_id, branch_id, coach_id, member_id, starts_at, ends_at,"
            f" status, cancelled_at) values (:gym, {BRANCH}, :coach, :member, :a, :b, :status,"
            " case when :status = 'cancelled' then now() end) returning id",
            gym=GYM,
            coach=COACH,
            member=member,
            a=january(day, hour),
            b=january(day, hour) + timedelta(minutes=90),
            status=status,
        )

    with without_approvals(api):
        session(6, 9, "completed")
        missed = session(6, 14, "booked")
        session(7, 10, "cancelled")
        session(8, 10, "booked")
    api.post("coach", f"{G}/sessions/{missed}/missed", expect=204)
    board = analytics(api)
    assert board["bookings"] == {"booked": 3, "finished": 1, "missed": 1, "cancelled": 1}
    assert cell(board, 1, 9)["sessions"] == 1 and cell(board, 2, 10)["sessions"] == 0
    mine = next(c for c in board["coaches"] if c["id"] == str(COACH))
    # They were added long after January 2020, so no working time is claimed for it.
    assert mine["booked_minutes"] == 3 * 90 and mine["working_minutes"] == 0


def test_working_time_and_who_works_in_each_hour(api):
    day = {"start": str(today()), "until": str(today())}
    before = analytics(api, **day)
    coach = make_coach(api, hours=("09:30", "17:00"))
    board = analytics(api, **day)
    more = [
        now["hour"]
        for old, now in zip(before["hours"], board["hours"], strict=True)
        if now["weekday"] == 1 and now["coaches"] == old["coaches"] + 1
    ]
    assert more == [*range(9, 17)]
    mine = next(c for c in board["coaches"] if c["id"] == coach)
    assert mine["working_minutes"] == 450 and mine["booked_minutes"] == 0


def test_days_off_are_taken_from_working_time_once(api):
    coach = make_coach(api, hours=("09:00", "17:00"))
    api.as_user("owner")
    noon, two, four = (at(today(), time(h)) for h in (12, 14, 16))
    api.sql(
        "insert into coach_time_off (gym_id, coach_id, starts_at, ends_at)"
        " values (:gym, :coach, :a, :c), (:gym, :coach, :b, :c)",
        gym=GYM,
        coach=coach,
        a=noon,
        b=two,
        c=four,
    )
    board = analytics(api, start=str(today()), until=str(today()))
    mine = next(c for c in board["coaches"] if c["id"] == coach)
    assert mine["working_minutes"] == 4 * 60


def pay(api, member, amount, moment, void=False) -> None:
    api.as_user("owner")
    api.sql(
        "insert into payments (id, gym_id, branch_id, member_id, amount, received_at,"
        f" idempotency_key) values (:id, :gym, {BRANCH}, :member, :amount, :at, gen_random_uuid())",
        id=(made := uuid4()),
        gym=GYM,
        member=member,
        amount=amount,
        at=moment,
    )
    if void:
        api.sql(
            "update payments set voided_at = now(), void_reason = 'Test' where id = :id", id=made
        )


def test_the_cash_trend_by_day_week_and_month(api):
    member = api.member()
    pay(api, member, 100, january(1, 0, 1))
    pay(api, member, 200, january(31, 23, 59))
    pay(api, member, 5000, january(15), void=True)
    pay(api, member, 7, january(31, 23, 59) + timedelta(minutes=1))  # 1 February
    month = analytics(api)
    assert (month["cash_by"], month["cash_total"], len(month["cash"])) == ("day", 300, 31)
    assert month["cash"][0] == {"day": "2020-01-01", "amount": 100}
    assert month["cash"][-1] == {"day": "2020-01-31", "amount": 200}
    fees = api.get("owner", f"{G}/cash", params={"day": "2020-01-01", "until": "2020-01-31"})
    assert fees["total"] == month["cash_total"]

    weeks = analytics(api, start="2020-01-01", until="2020-02-29")
    assert (weeks["cash_by"], weeks["cash_total"]) == ("week", 307)
    # The first week starts on Wednesday, the first day chosen. The others start on Monday.
    assert [w["day"] for w in weeks["cash"][:2]] == ["2020-01-01", "2020-01-06"]
    assert sum(w["amount"] for w in weeks["cash"]) == 307

    year = analytics(api, start="2020-01-01", until="2020-12-31")
    assert (year["cash_by"], len(year["cash"])) == ("month", 12)
    assert [m["amount"] for m in year["cash"][:3]] == [300, 7, 0]


def test_new_renewed_lost_and_returned(api):
    api.as_user("owner")
    api.sql("update gym_settings set grace_days = 5 where gym_id = :gym", gym=GYM)

    def moves(**period) -> tuple[int, ...]:
        found = analytics(api, **period)["movement"]
        return tuple(found[k] for k in ("new", "renewed", "lost", "returned"))

    member = api.member()
    # Ends on 10 January, so the last day of grace is the 15th.
    add_membership(api, member, date(2020, 1, 1), date(2020, 1, 10), january(1))
    assert moves() == (1, 0, 1, 0)
    assert moves(start="2020-01-01", until="2020-01-14") == (1, 0, 0, 0)
    assert moves(start="2020-01-15", until="2020-01-15") == (0, 0, 1, 0)

    # Renewed on the last day of grace: never lost.
    second = api.member()
    add_membership(api, second, date(2020, 1, 1), date(2020, 1, 10), january(1))
    add_membership(api, second, date(2020, 1, 11), date(2040, 1, 1), january(15, 23))
    assert moves() == (2, 1, 1, 0)

    # Back a day later: lost, then returned. It does not matter that the new one starts earlier.
    third = api.member()
    add_membership(api, third, date(2020, 1, 1), date(2020, 1, 10), january(1))
    add_membership(api, third, date(2020, 1, 11), date(2040, 1, 1), january(16))
    assert moves() == (3, 1, 2, 1)

    # Renewed early, and a cancelled membership that counts for nothing.
    fourth = api.member()
    add_membership(api, fourth, date(2020, 1, 1), date(2020, 1, 10), january(1))
    add_membership(api, fourth, date(2020, 1, 11), date(2040, 1, 1), january(5))
    gone = add_membership(api, api.member(), date(2020, 1, 1), date(2020, 1, 10), january(1))
    api.as_user("owner")
    api.sql(
        "update memberships set cancelled_at = now(), cancel_reason = 'Test' where id = :id",
        id=gone,
    )
    assert moves() == (4, 2, 2, 1)

    # Members from an import joined before RepDesk: they are not new, but they can be lost.
    imported = api.member()
    api.as_user("superadmin")
    api.sql(
        "update gyms set support_access_until = now() + interval '1 hour' where id = :gym", gym=GYM
    )
    api.sql(
        "insert into import_batches (id, gym_id, file_name) values (:id, :gym, 'test.csv')",
        id=(batch := uuid4()),
        gym=GYM,
    )
    api.sql(
        "insert into memberships (gym_id, member_id, plan_id, starts_on, expires_on, agreed_fee,"
        " created_at, import_batch_id) values (:gym, :member,"
        " (select id from plans where gym_id = :gym limit 1), '2020-01-01', '2020-01-10', 0,"
        " :at, :batch)",
        gym=GYM,
        member=imported,
        at=january(1),
        batch=batch,
    )
    assert moves() == (4, 2, 3, 1)


def test_someone_in_their_last_grace_day_is_not_lost_yet(api):
    api.as_user("owner")
    api.sql("update gym_settings set grace_days = 5 where gym_id = :gym", gym=GYM)
    period = {"start": str(today() - timedelta(days=5)), "until": str(today())}
    before = analytics(api, **period)["movement"]["lost"]
    ends = today() - timedelta(days=5)
    add_membership(api, api.member(), ends - timedelta(days=30), ends)
    assert analytics(api, **period)["movement"]["lost"] == before
    ends -= timedelta(days=1)
    add_membership(api, api.member(), ends - timedelta(days=30), ends)
    assert analytics(api, **period)["movement"]["lost"] == before + 1


def test_membership_types_add_up(api):
    member = api.member()
    add_membership(api, member, date(2020, 1, 1), date(2020, 1, 10), january(1))
    board = analytics(api)
    movement = board["movement"]
    sold = movement["new"] + movement["renewed"] + movement["returned"]
    assert sum(p["sold"] for p in board["plans"]) == sold == 1
    active = api.get("owner", f"{G}/dashboard")["active"]
    assert sum(p["members"] for p in board["plans"]) == active


def test_the_days_are_checked(api):
    tomorrow = str(today() + timedelta(days=1))
    for period in (
        {"start": "2020-02-01", "until": "2020-01-01"},
        {"start": str(today()), "until": tomorrow},
        {"start": "2020-01-01", "until": "2021-01-02"},
        {"start": "nonsense"},
    ):
        api.get("owner", f"{G}/analytics", 422, params=period)
    usual = api.get("owner", f"{G}/analytics")
    assert usual["until"] == str(today()) and usual["start"] == str(today() - timedelta(days=29))


def test_gyms_stay_apart(api):
    path = f"/gyms/{SLUG_B}/analytics"
    before = api.get("owner_b", path, params=JANUARY)
    member = api.member()
    visit(api, member, january(6))
    pay(api, member, 100, january(6))
    add_membership(api, member, date(2020, 1, 1), date(2020, 1, 10), january(1))
    assert api.get("owner_b", path, params=JANUARY) == before

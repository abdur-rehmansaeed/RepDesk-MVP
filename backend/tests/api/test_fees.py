from datetime import date, timedelta
from uuid import uuid4

import pytest

from app.core.values import last_day, today
from app.modules.fees.service import next_start
from tests.seed import GYM_A, GYM_B, seed_id

G = "/gyms/iron-house"
PLAN = str(seed_id(f"{GYM_A}:plan"))  # one month, Rs 4,000, admission Rs 1,000
DAY = timedelta(days=1)
RULES = ("from_expiry_within_grace", "from_payment_date")


@pytest.mark.parametrize(
    ("expired_days_ago", "rule", "starts"),
    [
        (-5, RULES[0], 6),  # early: the day after the old expiry
        (-5, RULES[1], 6),
        (0, RULES[0], 1),  # on the last day
        (0, RULES[1], 1),
        (1, RULES[0], 0),
        (3, RULES[0], -2),  # last day of grace: continues from the old expiry
        (3, RULES[1], 0),  # same day, other rule: starts today
        (4, RULES[0], 0),  # after grace: starts today
        (4, RULES[1], 0),
    ],
)
def test_renewal_start(expired_days_ago, rule, starts):
    day = date(2026, 3, 10)
    latest = {"expires_on": day - expired_days_ago * DAY}
    assert next_start(latest, 3, rule, day) == day + starts * DAY


@pytest.mark.parametrize(
    ("start", "value", "unit", "end"),
    [
        (date(2026, 1, 1), 1, "month", date(2026, 1, 31)),
        (date(2026, 1, 15), 1, "month", date(2026, 2, 14)),
        (date(2026, 1, 31), 1, "month", date(2026, 2, 28)),
        (date(2028, 1, 31), 1, "month", date(2028, 2, 29)),
        (date(2026, 11, 30), 3, "month", date(2027, 2, 28)),
        (date(2026, 12, 1), 12, "month", date(2027, 11, 30)),
        (date(2026, 3, 1), 30, "day", date(2026, 3, 30)),
    ],
)
def test_last_day(start, value, unit, end):
    assert last_day(start, value, unit) == end


def join(api, member: str, person: str = "staff", expect: int = 201, **body) -> dict:
    body = {"key": str(uuid4()), "plan_id": PLAN} | body
    return api.post(person, f"{G}/members/{member}/memberships", body, expect)


def pay(api, member: str, amount: int, expect: int = 201, key: str | None = None) -> dict:
    body = {"key": key or str(uuid4()), "amount": amount}
    return api.post("staff", f"{G}/members/{member}/payments", body, expect)


def show(api, member: str) -> dict:
    return api.get("staff", f"{G}/members/{member}")


def test_join_part_pay_and_clear_dues(api):
    member = api.member()
    key = str(uuid4())
    first = join(api, member, key=key, with_admission=True, amount_received=1500)
    # A retry of the same form returns the same receipt.
    assert join(api, member, key=key, with_admission=True, amount_received=1500) == first
    profile = show(api, member)
    assert (len(profile["memberships"]), len(profile["payments"])) == (1, 1)
    assert profile["balance"] == 3500
    assert "owes Rs 3,500" in pay(api, member, 3501, 409)["message"]
    pay(api, member, 3500)
    assert show(api, member)["balance"] == 0
    receipt = api.get("staff", f"{G}/receipts/{first['payment_id']}")
    assert (receipt["amount"], receipt["balance"]) == (1500, 0)
    assert sum(line["amount"] for line in receipt["lines"]) == 1500


def test_double_tap_records_one_payment(api):
    member = api.member()
    join(api, member)
    key = str(uuid4())
    assert pay(api, member, 1000, key=key) == pay(api, member, 1000, key=key)
    pay(api, member, 900, 409, key=key)
    assert show(api, member)["balance"] == 3000


def test_payment_clears_the_oldest_dues_first(api):
    member = api.member()
    extra = {"key": str(uuid4()), "kind": "personal_training", "amount": 500}
    extra |= {"due_on": str(today() - 9 * DAY)}
    join(api, member)
    api.post("staff", f"{G}/members/{member}/charges", extra, 201)
    pay(api, member, 700)
    owed = {c["kind"]: c["owed"] for c in show(api, member)["charges"]}
    assert owed == {"membership": 3800, "personal_training": 0}


def test_renewal_continues_after_the_old_expiry(api):
    member = api.member()
    join(api, member, starts_on=str(today() - 10 * DAY))
    expiry = date.fromisoformat(show(api, member)["expires_on"])
    options = api.get("staff", f"{G}/members/{member}/renewal")
    assert (options["starts_on"], options["is_new"]) == (str(expiry + DAY), False)
    join(api, member)
    profile = show(api, member)
    assert profile["memberships"][0]["starts_on"] == str(expiry + DAY)
    # The first fee is overdue. The second is not due yet.
    assert (profile["status"], profile["balance"], profile["overdue"]) == ("active", 8000, 4000)
    join(api, member, starts_on=str(expiry), expect=409)


def test_only_the_owner_discounts_with_a_reason(api):
    member = api.member()
    discount = {"discount": 500, "discount_reason": "Student"}
    join(api, member, expect=403, **discount)
    join(api, member, person="owner", expect=422, discount=500)
    join(api, member, person="owner", expect=422, discount=4001, discount_reason="Too much")
    join(api, member, person="owner", **discount)
    profile = show(api, member)
    assert profile["balance"] == 3500 and profile["charges"][0]["discounted_at"]
    pay(api, member, 3000)
    path = f"{G}/charges/{profile['charges'][0]['id']}/discount"
    api.post("staff", path, {"amount": 100, "reason": "Friend"}, 403)
    # A discount cannot go below what is already paid.
    api.post("owner", path, {"amount": 1500, "reason": "Friend"}, 409)
    api.post("owner", path, {"amount": 1000, "reason": "Friend"}, 204)
    assert show(api, member)["balance"] == 0
    other = api.member()
    join(api, other)
    [charge] = show(api, other)["charges"]
    assert charge["discounted_at"] is None
    path = f"{G}/charges/{charge['id']}/discount"
    api.post("owner", path, {"amount": 100, "reason": "Friend"}, 204)
    assert show(api, other)["charges"][0]["discounted_at"]


def test_voiding_a_payment_brings_the_dues_back(api):
    member = api.member()
    paid = join(api, member, amount_received=4000)["payment_id"]
    path = f"{G}/payments/{paid}/void"
    api.post("staff", path, {"reason": "Wrong amount"}, 403)
    api.post("owner", path, {"reason": " "}, 422)
    api.post("owner", path, {"reason": "Wrong amount"}, 204)
    assert "once" in api.post("owner", path, {"reason": "Wrong amount"}, 409)["message"]
    profile = show(api, member)
    assert (profile["balance"], profile["payments"][0]["void_reason"]) == (4000, "Wrong amount")
    receipt = api.get("staff", f"{G}/receipts/{paid}")
    assert receipt["voided_at"] and not receipt["imported"]


def test_cancelling_a_membership_voids_only_unpaid_charges(api):
    member = api.member()
    join(api, member, with_admission=True, amount_received=1000)
    profile = show(api, member)
    paid = {c["id"] for c in profile["charges"] if c["paid"]}
    unpaid = {c["id"] for c in profile["charges"]} - paid
    path = f"{G}/memberships/{profile['membership_id']}/cancel"
    api.post("staff", path, {"reason": "Moving away"}, 403)
    api.post("owner", path, {"reason": "Moving away"}, 204)
    profile = show(api, member)
    assert profile["status"] == "none"
    assert unpaid and {c["id"] for c in profile["charges"] if c["voided_at"]} == unpaid
    api.post("owner", path, {"reason": "Again"}, 409)


def shifts(before: dict, profile: dict) -> list[tuple[int, int]]:
    """How many days each membership's start and end moved."""

    def days(new: str, old: str) -> int:
        return (date.fromisoformat(new) - date.fromisoformat(old)).days

    old = {m["id"]: m for m in before["memberships"]}
    return [
        (
            days(m["starts_on"], old[m["id"]]["starts_on"]),
            days(m["expires_on"], old[m["id"]]["expires_on"]),
        )
        for m in sorted(profile["memberships"], key=lambda m: m["starts_on"])
    ]


def test_freeze_moves_expiry_and_later_renewals_and_ending_gives_days_back(api):
    member = api.member()
    join(api, member, starts_on=str(today() - 5 * DAY))
    first = show(api, member)["membership_id"]
    join(api, member)
    before = show(api, member)
    path = f"{G}/memberships/{first}/freeze"
    days = {"starts_on": str(today() - DAY), "ends_on": str(today() + 5 * DAY)}
    api.post("staff", path, days, 422)
    days["starts_on"] = str(today())
    assert api.post("staff", path, days, 201)["days"] == 6
    api.post("staff", path, days, 409)
    profile = show(api, member)
    assert shifts(before, profile) == [(0, 6), (6, 6)]
    assert (profile["status"], profile["frozen_until"]) == ("frozen", days["ends_on"])
    freeze = profile["freezes"][0]["id"]
    assert api.post("staff", f"{G}/freezes/{freeze}/end")["days_given_back"] == 6
    profile = show(api, member)
    assert shifts(before, profile) == [(0, 0), (0, 0)]
    assert (profile["status"], profile["freezes"]) == ("active", [])
    # The dates are free again.
    api.post("staff", path, days, 201)


def test_freeze_that_already_began_keeps_the_used_days(api):
    member = api.member()
    join(api, member, starts_on=str(today() - 5 * DAY))
    profile = show(api, member)
    days = {"starts_on": str(today()), "ends_on": str(today() + 4 * DAY)}
    api.post("staff", f"{G}/memberships/{profile['membership_id']}/freeze", days, 201)
    freeze = show(api, member)["freezes"][0]["id"]
    api.as_user("owner")
    api.sql("update freezes set starts_on = starts_on - 2 where id = :id", id=freeze)
    assert api.post("staff", f"{G}/freezes/{freeze}/end")["days_given_back"] == 5
    assert show(api, member)["freezes"][0]["ends_on"] == str(today() - DAY)
    api.post("staff", f"{G}/freezes/{freeze}/end", expect=409)


def test_daily_cash_counts_valid_payments_once(api):
    start = api.get("owner", f"{G}/cash")["total"]
    member = api.member()
    paid = join(api, member, amount_received=1000)["payment_id"]
    body = {"key": str(uuid4()), "amount": 500}
    api.post("owner", f"{G}/members/{member}/payments", body, 201)
    day = api.get("owner", f"{G}/cash")
    assert day["total"] - start == 1500
    assert day["total"] == sum(row["amount"] for row in day["by_staff"])
    # Staff see their own only, and only today.
    mine = api.get("staff", f"{G}/cash")
    assert {p["staff_name"] for p in mine["payments"]} == {"Iron House Staff"}
    api.get("staff", f"{G}/cash", 403, params={"day": str(today() - DAY)})
    api.post("owner", f"{G}/payments/{paid}/void", {"reason": "Mistake"}, 204)
    assert api.get("owner", f"{G}/cash")["total"] - start == 500
    assert member not in str(api.get("owner_b", "/gyms/lahore-fitness/cash"))


def test_money_actions_refuse_another_gyms_records(api):
    member, payment, charge, membership = (
        str(seed_id(f"{GYM_B}:{name}")) for name in ("member", "payment", "charge", "membership")
    )
    reason = {"reason": "Not mine"}
    days = {"starts_on": str(today()), "ends_on": str(today())}
    api.get("staff", f"{G}/members/{member}/renewal", 404)
    join(api, member, expect=404)
    pay(api, member, 100, 404)
    api.get("staff", f"{G}/receipts/{payment}", 404)
    api.post("owner", f"{G}/payments/{payment}/void", reason, 404)
    api.post("owner", f"{G}/charges/{charge}/void", reason, 404)
    api.post("owner", f"{G}/charges/{charge}/discount", reason | {"amount": 1}, 404)
    api.post("owner", f"{G}/memberships/{membership}/cancel", reason, 404)
    api.post("staff", f"{G}/memberships/{membership}/freeze", days, 404)


def test_the_same_fee_sent_twice_is_added_once(api):
    member, other = api.member(), api.member()
    fee = {"key": str(uuid4()), "kind": "admission", "amount": 500}
    path = f"{G}/members/{member}/charges"
    first = api.post("staff", path, fee, 201)
    assert api.post("staff", path, fee, 201) == first == {"id": fee["key"]}
    assert api.get("staff", f"{G}/members/{member}")["balance"] == 500
    api.post("staff", path, fee | {"key": str(uuid4())}, 201)  # a second fee on purpose
    assert api.get("staff", f"{G}/members/{member}")["balance"] == 1000
    # The key of someone else's fee does not pass as a success.
    answer = api.client.post(
        f"{G}/members/{other}/charges", json=fee, headers={"Authorization": "Bearer staff"}
    )
    assert answer.status_code >= 400

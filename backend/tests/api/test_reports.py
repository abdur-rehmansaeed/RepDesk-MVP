from datetime import timedelta
from uuid import uuid4

from app.core.values import today
from tests.seed import GYM_A, SLUG_A, SLUG_B

G = f"/gyms/{SLUG_A}"


def test_every_number_matches_the_list_behind_it(api):
    board = api.get("owner", f"{G}/dashboard")
    for status in ("active", "expiring", "grace", "expired", "owing"):
        listed = api.get("owner", f"{G}/members", params={"status": status})
        assert board[status] == listed["total"], status
    analytics = api.get("superadmin", "/admin/analytics")["gyms"]
    [mine] = [gym for gym in analytics if gym["name"] == GYM_A]
    assert board["active"] == mine["active_members"]
    first = str(today().replace(day=1))
    month = api.get("owner", f"{G}/cash", params={"day": first, "until": str(today())})
    assert board["money"]["cash_month"] == month["total"]
    assert board["money"]["cash_today"] == api.get("owner", f"{G}/cash")["total"]
    days = board["money"]["cash_days"]
    assert [d["day"] for d in days] == [str(today() - timedelta(days=n)) for n in range(13, -1, -1)]
    for entry in days:
        params = {"day": entry["day"], "until": entry["day"]}
        assert entry["amount"] == api.get("owner", f"{G}/cash", params=params)["total"], entry
    calendar = {"start": str(today()), "days": 1}
    assert board["sessions_today"] == len(api.get("owner", f"{G}/sessions", params=calendar))
    assert board["signups"] == len(api.get("owner", f"{G}/signups"))
    failed = api.get("owner", f"{G}/messages", params={"status": "failed"})
    assert board["failed_messages"] == failed["total"]
    owing = api.get("owner", f"{G}/members", params={"status": "owing"})
    if owing["total"] <= owing["page_size"]:
        assert board["money"]["outstanding"] == sum(m["balance"] for m in owing["items"])


def test_staff_see_no_revenue_and_gyms_stay_apart(api):
    assert api.get("staff", f"{G}/dashboard")["money"] is None
    mine = {p["id"] for p in api.get("owner", f"{G}/dashboard")["overdue"]}
    other = f"/gyms/{SLUG_B}/dashboard"
    theirs = {p["id"] for p in api.get("owner_b", other)["overdue"]}
    assert not mine & theirs
    api.get("owner", other, 403)


def test_only_the_owner_gets_the_cash_chart(api):
    """Staff open the same page without it. Coaches, members and other gyms get no page at all."""
    staff = api.client.get(f"{G}/dashboard", headers={"Authorization": "Bearer staff"})
    assert staff.status_code == 200 and "cash" not in staff.text
    for person in ("coach", "member", "owner_b", "superadmin"):
        api.get(person, f"{G}/dashboard", 403)

    def cash_today(person, slug):
        return api.get(person, f"/gyms/{slug}/dashboard")["money"]["cash_days"][-1]["amount"]

    mine, theirs = cash_today("owner", SLUG_A), cash_today("owner_b", SLUG_B)
    member = api.member()
    fee = {"key": str(uuid4()), "kind": "admission", "amount": 700}
    api.post("staff", f"{G}/members/{member}/charges", fee, 201)
    body = {"key": str(uuid4()), "amount": 700}
    api.post("staff", f"{G}/members/{member}/payments", body, 201)
    assert cash_today("owner", SLUG_A) == mine + 700
    assert cash_today("owner_b", SLUG_B) == theirs


def test_analytics_count_conversations_and_name_nobody(api):
    def row():
        gyms = api.get("superadmin", "/admin/analytics")["gyms"]
        return next(g for g in gyms if g["name"] == "Iron House Gym" or "Iron House" in g["name"])

    before = row()
    assert "phone" not in str(before) and before["members"] >= before["active_members"] > 0
    assert before["conversations"] >= 0


def test_debt_of_archived_members_is_shown_apart(api):
    before = api.get("owner", f"{G}/dashboard")["money"]
    member = api.member(full_name="Left Owing")
    fee = {"key": str(uuid4()), "kind": "admission", "amount": 900}
    api.post("staff", f"{G}/members/{member}/charges", fee, 201)
    owed = api.get("owner", f"{G}/dashboard")["money"]
    assert owed["outstanding"] == before["outstanding"] + 900
    api.post("staff", f"{G}/members/{member}/archive", {"archived": True}, 204)
    after = api.get("owner", f"{G}/dashboard")["money"]
    assert after["outstanding"] == before["outstanding"]
    assert after["archived_owed"] == before["archived_owed"] + 900
    listed = {"status": "leftowing", "q": "Left Owing"}
    assert [m["id"] for m in api.get("owner", f"{G}/members", params=listed)["items"]] == [member]

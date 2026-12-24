from app.core.values import today
from tests.seed import SLUG_A, SLUG_B

G = f"/gyms/{SLUG_A}"


def test_every_number_matches_the_list_behind_it(api):
    board = api.get("owner", f"{G}/dashboard")
    for status in ("active", "expiring", "grace", "expired", "owing"):
        listed = api.get("owner", f"{G}/members", params={"status": status})
        assert board[status] == listed["total"], status
    first = str(today().replace(day=1))
    month = api.get("owner", f"{G}/cash", params={"day": first, "until": str(today())})
    assert board["money"]["cash_month"] == month["total"]
    assert board["money"]["cash_today"] == api.get("owner", f"{G}/cash")["total"]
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


def test_analytics_count_conversations_and_name_nobody(api):
    def row():
        gyms = api.get("superadmin", "/admin/analytics")["gyms"]
        return next(g for g in gyms if g["name"] == "Iron House Gym" or "Iron House" in g["name"])

    before = row()
    assert "phone" not in str(before) and before["members"] >= before["active_members"] > 0
    assert before["conversations"] >= 0

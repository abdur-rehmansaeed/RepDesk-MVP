from datetime import timedelta
from uuid import uuid4

from app.core.values import today
from tests.seed import GYM_A, GYM_B, seed_id

G = "/gyms/iron-house"
PLAN = str(seed_id(f"{GYM_A}:plan"))


def join(api, member: str, **body) -> dict:
    body = {"key": str(uuid4()), "plan_id": PLAN} | body
    return api.post("staff", f"{G}/members/{member}/memberships", body, 201)


def test_new_member_gets_a_login_once_and_a_retry_adds_nothing(api):
    body = {"key": str(uuid4()), "full_name": "Ali Raza", "phone": "0311-1234567"}
    made = api.post("staff", f"{G}/members", body, 201)
    assert made["login"]["login"] == "+923111234567"
    assert made["login"]["temp_password"]
    again = api.post("staff", f"{G}/members", body, 201)
    assert (again["id"], again["login"]) == (made["id"], None)
    assert api.get("staff", f"{G}/members", params={"q": "0311 1234567"})["total"] == 1
    me = api.get(str(api.auth.logins["+923111234567"]), "/auth/me")
    assert (me["role"], me["must_change_password"]) == ("member", True)


def test_status_for_every_day_around_expiry(api):
    member = api.member()
    path = f"{G}/members/{member}"
    assert api.get("staff", path)["status"] == "none"
    join(api, member, starts_on=str(today()))
    grace = api.get("staff", f"{G}/settings")["grace_days"]
    expected = {
        20: "active",
        8: "active",
        7: "expiring",
        0: "expiring",
        -1: "grace",
        -grace: "grace",
        -grace - 1: "expired",
    }
    for days, status in expected.items():
        api.as_user("owner")
        api.sql(
            "update memberships set starts_on = :s, expires_on = :e where member_id = :m",
            s=today() + timedelta(days=days - 29),
            e=today() + timedelta(days=days),
            m=member,
        )
        assert api.get("staff", path)["status"] == status, days
        listed = api.get("staff", f"{G}/members", params={"status": status, "q": "Test Person"})
        assert member in [m["id"] for m in listed["items"]], days


def test_search_is_safe_and_finds_by_part_of_a_name(api):
    api.member(full_name="100% Fit_Person")

    def names(q):
        found = api.get("staff", f"{G}/members", params={"q": q})["items"]
        return [m["full_name"] for m in found]

    assert names("fit_p") == ["100% Fit_Person"]
    assert names("%") == ["100% Fit_Person"]
    assert names("' or 1=1 --") == []


def test_desk_cannot_see_or_change_another_gyms_member(api):
    other = seed_id(f"{GYM_B}:member")
    api.get("staff", f"{G}/members/{other}", 404)
    edit = {"full_name": "X", "phone": "03111234567", "joined_on": "2026-01-01"}
    api.put("staff", f"{G}/members/{other}", edit | {"whatsapp_consent": True}, 404)
    api.post("staff", f"{G}/members/{other}/login", expect=404)
    api.post("staff", f"{G}/members/{other}/archive", {"archived": True}, 404)
    api.post("owner", f"{G}/members/{other}/erase", expect=403)
    assert str(other) not in [m["id"] for m in api.get("staff", f"{G}/members")["items"]]


def test_phone_change_moves_the_login_and_is_logged(api):
    member = seed_id(f"{GYM_A}:member")
    old = api.get("staff", f"{G}/members/{member}")
    edit = {"full_name": old["full_name"], "joined_on": old["joined_on"]}
    edit |= {"phone": "03119999999", "whatsapp_consent": True}
    api.put("staff", f"{G}/members/{member}", edit, 204)
    assert api.auth.logins["+923119999999"] == api.auth.ids["+923000000001"]
    assert api.get("member", f"{G}/me")["phone"] == "+923119999999"
    actions = [row["action"] for row in api.get("owner", f"{G}/activity")]
    assert actions[0] == "member_phone_changed"
    # A number that already signs in to another account is refused.
    api.put("staff", f"{G}/members/{member}", edit | {"phone": "03000000002"}, 409)


def test_member_sees_only_their_own_page(api):
    mine = api.get("member", f"{G}/me")
    assert mine["id"] == str(seed_id(f"{GYM_A}:member"))
    assert len(mine["payments"]) >= 1
    # Another member's receipt in the same gym is not found.
    paid = join(api, api.member(), amount_received=1000)["payment_id"]
    api.get("staff", f"{G}/receipts/{paid}")
    api.get("member", f"{G}/me/receipts/{paid}", 404)
    api.get("member", f"{G}/me/receipts/{mine['payments'][0]['id']}")


def test_archived_member_loses_their_page_and_can_come_back(api):
    member = seed_id(f"{GYM_A}:member")
    api.post("staff", f"{G}/members/{member}/archive", {"archived": True}, 204)
    api.get("member", f"{G}/me", 403)
    api.post("staff", f"{G}/members/{member}/archive", {"archived": False}, 204)
    api.get("member", f"{G}/me")


def test_erasing_removes_the_person_and_keeps_the_money(api):
    member = seed_id(f"{GYM_A}:member")
    api.post("staff", f"{G}/members/{member}/erase", expect=403)
    before = api.get("owner", f"{G}/members/{member}")
    api.post("owner", f"{G}/members/{member}/erase", expect=204)
    after = api.get("owner", f"{G}/members/{member}")
    assert (after["full_name"], after["phone"]) == ("Deleted member", None)
    assert after["status"] == "archived"
    assert after["payments"] == before["payments"]
    assert api.auth.deleted == [api.auth.ids["+923000000001"]]
    api.get("member", "/auth/me", 403)
    api.post("owner", f"{G}/members/{member}/archive", {"archived": False}, 409)
    # The phone number is left nowhere else.
    api.as_user("owner")
    assert api.value("select count(*) from outbox where to_phone = '+923000000001'") == 0


def test_export_has_every_member_and_no_live_formulas(api):
    api.member(full_name="=HYPERLINK(1)", phone="03115550000")
    text = api.get("owner", f"{G}/members/export").content.decode("utf-8-sig")
    assert "'=HYPERLINK(1),03115550000" in text
    assert len(text.splitlines()) - 1 == api.get("owner", f"{G}/members")["total"]
    assert "Lahore Fitness" not in text


def test_support_access_is_needed_to_see_members(api):
    gym = seed_id(f"{GYM_A}:gym")
    api.post("superadmin", f"/admin/gyms/{gym}/support", {"open": False}, 204)
    api.get("superadmin", f"/admin/gyms/{gym}/members", 403)
    api.post("superadmin", f"/admin/gyms/{gym}/support", {"open": True}, 204)
    assert api.get("superadmin", f"/admin/gyms/{gym}/members")["total"] >= 2
    member = seed_id(f"{GYM_A}:member")
    assert api.get("superadmin", f"/admin/gyms/{gym}/members/{member}")["payments"]
    other = seed_id(f"{GYM_B}:member")
    api.get("superadmin", f"/admin/gyms/{gym}/members/{other}", 404)

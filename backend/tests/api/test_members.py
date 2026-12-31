import io
from datetime import datetime, timedelta
from uuid import uuid4

import openpyxl

from app.core import auth
from app.core.errors import AppError
from app.core.tenancy import Context
from app.core.values import normalise_phone, today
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
    edit |= {"updated_at": "2026-01-01T00:00:00Z"}
    api.put("staff", f"{G}/members/{other}", edit | {"whatsapp_consent": True}, 404)
    api.post("staff", f"{G}/members/{other}/login", expect=404)
    api.post("staff", f"{G}/members/{other}/archive", {"archived": True}, 404)
    api.post("owner", f"{G}/members/{other}/erase", expect=403)
    assert str(other) not in [m["id"] for m in api.get("staff", f"{G}/members")["items"]]


def test_phone_change_moves_the_login_and_is_logged(api):
    api.lend_member_login()
    member = seed_id(f"{GYM_A}:member")
    old = api.get("staff", f"{G}/members/{member}")
    edit = {"full_name": old["full_name"], "joined_on": old["joined_on"]}
    edit |= {"phone": "03119999999", "whatsapp_consent": True, "updated_at": old["updated_at"]}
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
    api.lend_member_login()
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


def test_the_login_is_deleted_after_every_check_and_with_nothing_locked(api, monkeypatch):
    api.lend_member_login()
    member = seed_id(f"{GYM_A}:member")
    path = f"{G}/members/{member}/erase"
    before = api.get("owner", f"{G}/members/{member}")
    for person, where, status in (
        ("staff", path, 403),
        ("coach", path, 403),
        ("member", path, 403),
        ("owner_b", path, 403),
        ("owner_b", path.replace("iron-house", "lahore-fitness"), 403),
        ("owner", f"{G}/members/{uuid4()}/erase", 403),
    ):
        api.post(person, where, expect=status)
    assert api.auth.deleted == []

    def delete_login(auth_id):
        # Supabase would wait for an open transaction that has changed this person.
        assert not api.conn.in_nested_transaction()
        assert api.get("owner", f"{G}/members/{member}") == before
        api.auth.deleted.append(auth_id)

    monkeypatch.setattr(auth, "delete_login", delete_login)
    api.post("owner", path, expect=204)
    assert api.auth.deleted == [api.auth.ids["+923000000001"]]
    assert api.get("owner", f"{G}/members/{member}")["full_name"] == "Deleted member"


def test_a_failed_deletion_can_be_tried_again(api, monkeypatch):
    api.lend_member_login()
    member = seed_id(f"{GYM_A}:member")
    path = f"{G}/members/{member}/erase"
    before = api.get("owner", f"{G}/members/{member}")

    def fail(*_, **__):
        raise AppError(503, "Not now")

    # Supabase does not answer: nothing has changed.
    with monkeypatch.context() as broken:
        broken.setattr(auth, "delete_login", fail)
        api.post("owner", path, expect=503)
    assert api.get("owner", f"{G}/members/{member}") == before
    # The login is deleted, but saving fails: the member is still there.
    with monkeypatch.context() as broken:
        broken.setattr(Context, "audit", fail)
        api.post("owner", path, expect=503)
    assert len(api.auth.deleted) == 1
    assert api.get("owner", f"{G}/members/{member}") == before
    api.post("owner", path, expect=204)
    assert api.get("owner", f"{G}/members/{member}")["full_name"] == "Deleted member"


def test_a_member_whose_login_is_already_gone_can_be_deleted(api):
    """What a retry finds: Supabase has deleted the login and emptied auth_user_id."""
    member, user = api.member(), str(uuid4())
    api.as_user("owner")
    api.sql(
        "insert into users (id, full_name, email) values (:id, 'Test Person', :email)",
        id=user,
        email=f"{user}@example.com",
    )
    api.sql(
        "insert into gym_users (gym_id, user_id, role) values (:gym, :id, 'member')",
        gym=seed_id(f"{GYM_A}:gym"),
        id=user,
    )
    api.sql("update members set user_id = :user where id = :id", user=user, id=member)
    api.post("owner", f"{G}/members/{member}/erase", expect=204)
    assert api.auth.deleted == []
    assert api.get("owner", f"{G}/members/{member}")["full_name"] == "Deleted member"
    api.as_user("owner")
    assert api.value("select full_name from users where id = :id", id=user) == "Deleted member"


def test_export_has_every_member_and_no_live_formulas(api):
    api.member(full_name="=HYPERLINK(1)", phone="03115550000")
    file = api.get("owner", f"{G}/members/export").content
    head, *rows = openpyxl.load_workbook(io.BytesIO(file)).active.iter_rows()
    assert [cell.value for cell in head][:3] == ["Name", "Phone", "Joined"]
    assert len(rows) == api.get("owner", f"{G}/members")["total"]
    [name, phone, joined, *_] = next(row for row in rows if row[0].value == "=HYPERLINK(1)")
    assert (name.data_type, phone.data_type) == ("s", "s")  # text, not a formula or a number
    assert phone.value == "03115550000" and joined.value.date() == today()
    assert "Lahore Fitness" not in str([[cell.value for cell in row] for row in rows])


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


def test_an_old_form_does_not_overwrite_a_newer_change(api):
    member = api.member()
    old = api.get("staff", f"{G}/members/{member}")
    edit = {key: old[key] for key in ("phone", "joined_on", "updated_at")}
    edit |= {"full_name": "New Name", "whatsapp_consent": False}
    earlier = str(datetime.fromisoformat(old["updated_at"]) - timedelta(seconds=1))
    refused = api.put("staff", f"{G}/members/{member}", edit | {"updated_at": earlier}, 409)
    assert "Someone changed this member" in refused["message"]
    assert api.get("staff", f"{G}/members/{member}")["full_name"] == old["full_name"]
    api.put("staff", f"{G}/members/{member}", edit, 204)
    seen = api.get("staff", f"{G}/members/{member}")
    assert seen["full_name"] == "New Name" and seen["whatsapp_opted_out_at"]


def test_urdu_digits_and_impossible_values(api):
    assert normalise_phone("۰۳۰۰ ۱۲۳۴۵۶۷") == normalise_phone("0300-1234567") == "+923001234567"
    assert normalise_phone("0300 ۱۲۳4567") == "+923001234567"
    member = api.member(phone="٠٣١١٧٦٥٤٣٢١")
    assert api.get("staff", f"{G}/members/{member}")["phone"] == "+923117654321"
    body = {"full_name": "Test Person", "phone": "03111234567", "create_login": False}
    for joined in ("0001-01-01", "1949-12-31", "2999-01-01"):
        new = body | {"key": str(uuid4()), "joined_on": joined}
        assert "join date" in api.post("staff", f"{G}/members", new, 422)["message"]
    # Hidden characters and huge numbers get a plain answer, not "Something went wrong".
    hidden = body | {"key": str(uuid4()), "full_name": "A\x00B"}
    assert "not valid" in api.post("staff", f"{G}/members", hidden, 422)["message"]
    assert "not valid" in api.get("staff", f"{G}/members?q=a%00b", 422)["message"]
    assert "not valid" in api.get("staff", f"{G}/members?page={10**30}", 422)["message"]
    plan = api.get("staff", f"{G}/plans")[0]["id"]
    late = {"key": str(uuid4()), "plan_id": plan, "starts_on": "9999-12-31"}
    api.post("staff", f"{G}/members/{member}/memberships", late, 422)


def test_a_retry_after_a_lost_answer_gives_no_password(api):
    body = {"key": str(uuid4()), "full_name": "Test Person", "phone": "03117654322"}
    assert api.post("staff", f"{G}/members", body, 201)["login"]
    assert api.post("staff", f"{G}/members", body, 201) == {"id": body["key"], "login": None}
    seen = api.get("staff", f"{G}/members/{body['key']}")
    assert seen["has_login"] and seen["coming_sessions"] == 0

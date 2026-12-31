from uuid import uuid4

from app.core import storage
from tests.seed import GYM_A, GYM_B, PEOPLE, seed_id

G, B = "/gyms/iron-house", "/gyms/lahore-fitness"
SETTINGS = {
    "grace_days": 5,
    "renewal_rule": "from_payment_date",
    "booking_cutoff_minutes": 120,
    "pt_fee_mode": "included",
    "send_from": "09:00:00",
    "send_until": "20:00:00",
    "block_booking_when_overdue": False,
}
PLAN = {"name": "Quarter", "duration_value": 3, "duration_unit": "month", "fee": 9000}
COACH = {"display_name": "Coach Two", "coach_type": "personal", "monthly_pt_fee": 9000}


def test_owner_changes_profile_and_settings(api):
    body = {
        "name": "Iron House",
        "address": "Mall Road",
        "phone": "042 111",
        "opening_hours": [{"day": 1, "opens": "06:00:00", "closes": "22:00:00"}],
    }
    api.put("owner", f"{G}/profile", body, 204)
    assert api.get("member", f"{G}/profile") == body | {"has_logo": False}
    api.put("owner", f"{G}/settings", SETTINGS, 204)
    assert api.get("staff", f"{G}/settings") == SETTINGS
    bad = SETTINGS | {"send_until": "08:00:00"}
    assert "later than" in api.put("owner", f"{G}/settings", bad, 422)["message"]
    # The other gym is unchanged.
    assert api.get("owner_b", f"{B}/settings")["grace_days"] != 5
    actions = [row["action"] for row in api.get("owner", f"{G}/activity")]
    assert actions[:2] == ["settings_changed", "profile_changed"]


def test_logo_must_be_a_small_image_and_is_stored_under_its_gym(api, monkeypatch):
    saved = {}

    def save(gym_id, name, data, content_type):
        path = f"{gym_id}/{name}"
        saved[path] = data
        return path

    monkeypatch.setattr(storage, "save", save)
    monkeypatch.setattr(storage, "read", lambda path: saved[path])
    api.get(None, "/public/logos/iron-house", 404)
    png = b"\x89PNG\r\n\x1a\n123"

    def send(data, expect):
        api.call("PUT", "owner", f"{G}/logo", expect, files={"file": ("logo.png", data)})

    send(b"<svg onload=alert(1)>", 422)
    send(png + b"0" * (2 * 1024 * 1024), 413)
    send(png, 204)
    assert list(saved) == [f"{seed_id(f'{GYM_A}:gym')}/logo"]
    shown = api.get(None, "/public/logos/iron-house")
    assert (shown.content, shown.headers["content-type"]) == (png, "image/png")


def test_price_change_leaves_existing_memberships_alone(api):
    plan = api.post("owner", f"{G}/plans", PLAN, 201)["id"]
    api.post("owner", f"{G}/plans", PLAN, 409)
    member = api.member()
    path = f"{G}/members/{member}"
    api.post("staff", f"{path}/memberships", {"key": str(uuid4()), "plan_id": plan}, 201)
    api.put("owner", f"{G}/plans/{plan}", PLAN | {"fee": 12000}, 204)
    profile = api.get("staff", path)
    assert (profile["memberships"][0]["agreed_fee"], profile["balance"]) == (9000, 9000)
    api.post("owner", f"{G}/plans/{plan}/archive", {"archived": True}, 204)
    api.post("staff", f"{path}/memberships", {"key": str(uuid4()), "plan_id": plan}, 404)
    # Another gym's plan cannot be changed or used.
    other = str(seed_id(f"{GYM_B}:plan"))
    api.put("owner", f"{G}/plans/{other}", PLAN | {"name": "X"}, 404)
    api.post("staff", f"{path}/memberships", {"key": str(uuid4()), "plan_id": other}, 404)


def test_owner_adds_staff_and_coaches_and_turns_access_off(api):
    new = {"full_name": "Desk Two", "email": "desk2@example.com", "role": "staff"}
    desk = api.post("owner", f"{G}/staff", new, 201)
    auth_id = str(api.auth.logins["desk2@example.com"])
    assert api.get(auth_id, "/auth/me")["role"] == "staff"
    new = {"full_name": "Coach Two", "email": "c2@example.com", "role": "coach"}
    api.post("owner", f"{G}/staff", new, 422)
    coach = api.post("owner", f"{G}/staff", new | {"coach": COACH}, 201)
    assert "Coach Two" in [c["display_name"] for c in api.get("staff", f"{G}/coaches")]
    row = next(p for p in api.get("owner", f"{G}/staff") if p["user_id"] == coach["id"])
    assert (row["role"], row["must_change_password"]) == ("coach", True)
    assert row["coach_id"]
    api.put("owner", f"{G}/staff/{desk['id']}", {"is_active": False}, 204)
    api.get(auth_id, "/auth/me", 403)
    # The owner cannot be turned off, and other gyms' staff cannot be reached.
    api.put("owner", f"{G}/staff/{seed_id(f'{GYM_A}:owner')}", {"is_active": False}, 404)
    other = seed_id(f"{GYM_B}:staff")
    api.put("owner", f"{G}/staff/{other}", {"is_active": False}, 404)
    api.post("owner", f"{G}/staff/{other}/reset-password", expect=404)


def test_owner_resets_staff_and_can_also_be_a_coach(api):
    staff = seed_id(f"{GYM_A}:staff")
    made = api.post("owner", f"{G}/staff/{staff}/reset-password")
    assert api.auth.passwords[api.auth.ids[PEOPLE["staff"]]] == made["temp_password"]
    owner = str(seed_id(f"{GYM_A}:owner"))
    coach = api.post("owner", f"{G}/coaches", COACH | {"user_id": owner}, 201)["id"]
    api.post("owner", f"{G}/coaches", COACH | {"user_id": owner}, 409)
    api.put("owner", f"{G}/coaches/{coach}", COACH | {"is_active": False}, 204)
    assert coach not in [c["id"] for c in api.get("member", f"{G}/coaches")]
    member = str(seed_id(f"{GYM_A}:member_user"))
    api.post("owner", f"{G}/coaches", COACH | {"user_id": member}, 404)


def test_turning_access_off_can_also_stop_the_bookings(api):
    def add(email):
        new = {"full_name": "Coach Leaving", "email": email, "role": "coach", "coach": COACH}
        return api.post("owner", f"{G}/staff", new, 201)["id"]

    def coaching(user):
        row = next(p for p in api.get("owner", f"{G}/staff") if p["user_id"] == user)
        return row["is_active"], row["is_coaching"]

    stays, leaves = add("stays@example.com"), add("leaves@example.com")
    assert coaching(stays) == (True, True)
    api.put("owner", f"{G}/staff/{stays}", {"is_active": False}, 204)
    assert coaching(stays) == (False, True)  # as before: they can still be booked
    api.put("owner", f"{G}/staff/{leaves}", {"is_active": False, "stop_coaching": True}, 204)
    assert coaching(leaves) == (False, False)

from sqlalchemy import text

from app.worker import scheduler
from tests.seed import GYM_A, PEOPLE, seed_id

GYM = f"/admin/gyms/{seed_id(f'{GYM_A}:gym')}"
NEW = {"name": "Iron House", "owner_name": "New Owner", "owner_email": "New.Owner@Example.com "}


def test_new_gym_and_owner_work_straight_away(api):
    made = api.post("superadmin", "/admin/gyms", NEW, 201)
    assert made["login"] == "new.owner@example.com"
    owner = str(api.auth.logins[made["login"]])
    assert api.auth.passwords[api.auth.logins[made["login"]]] == made["temp_password"]

    me = api.get(owner, "/auth/me")
    # Same name as an existing gym, so the address gets a number.
    assert me["gym_slug"].startswith("iron-house-")
    assert (me["role"], me["must_change_password"]) == ("owner", True)

    detail = api.get("superadmin", f"/admin/gyms/{made['id']}")
    assert (detail["monthly_fee"], detail["owner_name"]) == (5000, "New Owner")
    api.sql("select set_config('app.gym_id', :g, true)", g=made["id"])
    rules = api.sql(
        "select trigger, offset_days, is_on from reminder_rules where gym_id = :g order by 1, 2",
        g=made["id"],
    ).all()
    assert [tuple(r) for r in rules] == [
        ("expiry", -2, True),
        ("expiry", 0, True),
        ("expiry", 3, True),
        ("overdue", 3, False),
        ("partial_dues", 3, False),
    ]


def test_owner_email_can_be_used_once_and_no_login_is_left_behind(api):
    api.post("superadmin", "/admin/gyms", NEW | {"owner_email": PEOPLE["owner"]}, 409)
    # A coach's email is refused too, and the gym is not half created.
    api.post("superadmin", "/admin/gyms", NEW | {"owner_email": PEOPLE["coach_b"]}, 409)
    assert len(api.get("superadmin", "/admin/gyms")) >= 2
    api.as_user("superadmin")
    assert api.value("select count(*) from gyms where name = 'Iron House'") == 1


def test_suspending_blocks_access_at_once(api):
    api.get("staff", "/auth/me")
    api.post("superadmin", f"{GYM}/suspend", expect=204)
    assert api.get("staff", "/auth/me", 403)["code"] == "gym_paused"
    api.get("staff_b", "/auth/me")
    api.post("superadmin", f"{GYM}/reactivate", expect=204)
    api.get("staff", "/auth/me")


def test_billing_and_marking_as_received(api):
    terms = {"monthly_fee": 7000, "due_day": 10, "ai_monthly_tokens": 5}
    api.put("superadmin", f"{GYM}/billing", terms, 204)
    detail = api.get("superadmin", GYM)
    assert {k: detail[k] for k in terms} == terms
    invoice = detail["invoices"][0]
    path = f"{GYM}/invoices/{invoice['id']}/received"
    api.post("superadmin", path, {"received": True, "note": "Cash"}, 204)
    assert api.get("superadmin", GYM)["invoices"][0]["received_at"]
    api.post("superadmin", path, {"received": False}, 204)
    assert api.get("superadmin", GYM)["invoices"][0]["received_at"] is None
    # The gym itself never sees what it pays through its own tables.
    api.as_user("owner")
    assert api.value("select count(*) from gym_accounts") == 0


def test_support_access_opens_closes_and_is_logged(api):
    api.post("superadmin", f"{GYM}/support", {"open": True}, 204)
    assert api.get("superadmin", GYM)["support_until"]
    api.post("superadmin", f"{GYM}/support", {"open": False}, 204)
    assert api.get("superadmin", GYM)["support_until"] is None
    api.as_user("owner")
    actions = api.sql("select action from audit_log order by id desc limit 2").scalars().all()
    assert actions == ["support_access_closed", "support_access_opened"]


def test_owner_reset_gives_a_temporary_password(api):
    made = api.post("superadmin", f"{GYM}/owner/reset-password")
    assert api.auth.passwords[api.auth.ids[PEOPLE["owner"]]] == made["temp_password"]
    assert api.get("owner", "/auth/me")["must_change_password"]


def test_invoices_are_created_once_a_month(worker):
    scheduler.create_invoices()
    assert scheduler.create_invoices() == 0
    # One invoice per gym and month, and none for the month a gym joined in.
    early = worker.execute(
        text(
            "select count(*) from saas_invoices i join gyms g on g.id = i.gym_id"
            " where i.note is null and i.created_at > now() - interval '1 minute'"
            " and i.period_month <= app.local_day(g.created_at)"
        )
    ).scalar()
    assert early == 0

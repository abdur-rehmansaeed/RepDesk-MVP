"""Development only: gives the demo people sign-ins, all with TEST_ACCOUNT_PASSWORD.

Also makes the gym "Test Browser", which the browser tests use, with one login per role, the gym
"Test Messages" for the worker's tests, and unused logins that the API tests borrow.
Safe to run again. Run from the backend folder:
.\\.venv\\Scripts\\python -m scripts.create_test_accounts
"""

import hashlib
import sys
from uuid import UUID, uuid4

from sqlalchemy import text

from app.core import auth, db
from app.core.config import settings
from app.core.tenancy import open_context
from app.modules.gyms.admin import NewGym, create_gym
from app.modules.gyms.staff import CoachBody, NewPerson, add_person
from app.modules.members.router import NewMember, create_member
from app.modules.plans.router import PlanBody, add_plan
from app.modules.whatsapp import admin as whatsapp

GYMS = ["Iron House", "Lahore Fitness"]
SPARE_LOGINS = [f"spare{n}@test.example.com" for n in range(1, 25)]


TEST_GYM = "Test Browser"
TEST_SLUG = "test-browser"
TEST_LOGINS = {
    "owner": "owner@test.example.com",
    "staff": "staff@test.example.com",
    "coach": "coach@test.example.com",
    "member": "+923000000003",
}


MESSAGES_OWNER = "messages-owner@test.example.com"


def demo_id(name: str) -> UUID:
    return UUID(hashlib.md5(name.encode()).hexdigest())


def make_messages_gym(superadmin_auth: UUID, password: str) -> None:
    """A gym with practice WhatsApp and reminders at any hour, for the worker's tests."""
    with open_context({"sub": str(superadmin_auth)}) as ctx:
        gym_id = ctx.value("select id from gyms where slug = 'test-messages'")
        if gym_id:
            return
        gym_id = create_gym(
            ctx, NewGym(name="Test Messages", owner_name="Test Owner", owner_email=MESSAGES_OWNER)
        ).id
        owner = ctx.one(
            "select id, auth_user_id from users where email = :email", email=MESSAGES_OWNER
        )
    with open_context({"sub": str(superadmin_auth)}, gym_id=gym_id) as ctx:
        whatsapp.save_app(ctx, whatsapp.MetaApp(app_id="90001", app_secret="practice"))
        ids = {"waba_id": "90001", "phone_number_id": "90001", "access_token": "practice"}
        whatsapp.connect(ctx, whatsapp.Connect(**ids))
    own_password(owner["id"], owner["auth_user_id"], gym_id, password)
    with open_context({"sub": str(owner["auth_user_id"])}, slug="test-messages") as ctx:
        ctx.run(
            "update gym_settings set send_from = '00:00', send_until = '23:59:59'"
            " where gym_id = :gym"
        )
        ctx.run("update reminder_rules set send_time = '00:00', is_on = true where gym_id = :gym")
        add_plan(ctx, PlanBody(name="Monthly", duration_value=1, duration_unit="month", fee=3000))
    print("ready: Test Messages")


def own_password(user_id: UUID, auth_id: UUID, gym_id: UUID, password: str) -> None:
    """Puts the temporary password behind them, as they would on screen."""
    auth.set_password(auth_id, password)
    with db.transaction(user_id, gym_id) as conn:
        conn.execute(
            text(
                "update users set must_change_password = false, temp_password_expires_at = null"
                " where id = :id"
            ),
            {"id": user_id},
        )


def make_test_gym(superadmin_auth: UUID, password: str) -> None:
    with open_context({"sub": str(superadmin_auth)}) as ctx:
        if ctx.value("select 1 from gyms where slug = :slug", slug=TEST_SLUG):
            return
        create_gym(
            ctx,
            NewGym(name=TEST_GYM, owner_name="Test Owner", owner_email=TEST_LOGINS["owner"]),
        )
        owner = ctx.value(
            "select auth_user_id from users where email = :email", email=TEST_LOGINS["owner"]
        )
    with open_context({"sub": str(owner)}, slug=TEST_SLUG) as ctx:
        coach = CoachBody(display_name="Test Coach", coach_type="both", monthly_pt_fee=6000)
        for role, body in (("staff", None), ("coach", coach)):
            add_person(
                ctx,
                NewPerson(
                    full_name=f"Test {role.title()}",
                    email=TEST_LOGINS[role],
                    role=role,
                    coach=body,
                ),
            )
        create_member(
            ctx, NewMember(key=uuid4(), full_name="Test Member", phone=TEST_LOGINS["member"])
        )
        add_plan(
            ctx,
            PlanBody(
                name="Monthly",
                duration_value=1,
                duration_unit="month",
                fee=3000,
                admission_fee=1000,
            ),
        )
        people = ctx.all("select id, auth_user_id from users where auth_user_id is not null")
        gym_id = ctx.gym_id
    for person in people:
        own_password(person["id"], person["auth_user_id"], gym_id, password)
    print(f"ready: {TEST_GYM}, {', '.join(TEST_LOGINS.values())}")


def main() -> None:
    password = settings.test_account_password.get_secret_value()
    if settings.app_env != "development" or not password:
        sys.exit("Only for development, with TEST_ACCOUNT_PASSWORD set in backend/.env.")
    logins = {
        user.get("email") or f"+{user['phone']}": UUID(user["id"])
        for user in auth.admin("GET", "/users?per_page=1000")["users"]
    }
    for login in SPARE_LOGINS:
        if login not in logins:
            auth.create_login(login, auth.new_temp_password())

    superadmin = demo_id("superadmin")
    people = [(superadmin, superadmin, None, "superadmin")]
    for gym in GYMS:
        gym_id = demo_id(f"{gym}:gym")
        for person in ("owner", "staff", "coach_user"):
            people.append((demo_id(f"{gym}:{person}"), superadmin, gym_id, person))
        # Only the gym itself can see its members' logins.
        member = demo_id(f"{gym}:member_user")
        people.append((member, demo_id(f"{gym}:owner"), gym_id, "member"))

    for user_id, acting, gym_id, person in people:
        with db.transaction(acting, gym_id) as conn:
            row = conn.execute(
                text(
                    "select coalesce(email, phone) as login, auth_user_id from users where id = :id"
                ),
                {"id": user_id},
            ).one()
            auth_id = row.auth_user_id or logins.get(row.login)
            if auth_id:
                auth.set_password(auth_id, password)
            else:
                auth_id = auth.create_login(row.login, password)
            if not row.auth_user_id:
                conn.execute(
                    text(
                        "select app.issue_temp_password(:id, :auth)"
                        if person == "member"
                        else "update users set auth_user_id = :auth where id = :id"
                    ),
                    {"id": user_id, "auth": auth_id},
                )
        with db.transaction(user_id, gym_id) as conn:
            conn.execute(
                text(
                    "update users set must_change_password = false, temp_password_expires_at = null"
                    " where id = :id"
                ),
                {"id": user_id},
            )
        print(f"ready: {person:<11} {row.login}")
        if person == "superadmin":
            superadmin_auth = auth_id
    make_test_gym(superadmin_auth, password)
    make_messages_gym(superadmin_auth, password)


if __name__ == "__main__":
    main()

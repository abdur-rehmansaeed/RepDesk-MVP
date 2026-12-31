"""Rules the database enforces inside one gym."""

from uuid import uuid4

import pytest

from tests.seed import GYM_A, seed_id

GYM = seed_id(f"{GYM_A}:gym")
BRANCH = seed_id(f"{GYM_A}:branch")
MEMBER = seed_id(f"{GYM_A}:member")
MEMBER_2 = seed_id(f"{GYM_A}:member2")
COACH = seed_id(f"{GYM_A}:coach")
PLAN = seed_id(f"{GYM_A}:plan")


def add_charge(db, amount=1000, member=MEMBER, batch=None, discount=0):
    charge = uuid4()
    db.run(
        "insert into charges (id, gym_id, member_id, kind, amount, discount_amount,"
        " discount_reason, due_on, import_batch_id)"
        " values (:id, :gym, :member, 'membership', :amount, :discount,"
        " case when :discount > 0 then 'Friend' end, '2030-01-01', :batch)",
        id=charge, gym=GYM, member=member, amount=amount, discount=discount, batch=batch,
    )  # fmt: skip
    return charge


ADD_PAYMENT = (
    "insert into payments (id, gym_id, branch_id, member_id, amount, idempotency_key,"
    " import_batch_id) values (:id, :gym, :branch, :member, :amount, :key, :batch)"
)


def add_payment(db, amount=1000, member=MEMBER, batch=None):
    payment = uuid4()
    db.run(
        ADD_PAYMENT,
        id=payment, gym=GYM, branch=BRANCH, member=member, amount=amount, key=uuid4(), batch=batch,
    )  # fmt: skip
    return payment


ALLOCATE = (
    "insert into payment_allocations (gym_id, payment_id, charge_id, amount)"
    " values (:gym, :payment, :charge, :amount)"
)


def allocate(db, payment, charge, amount):
    db.run(ALLOCATE, gym=GYM, payment=payment, charge=charge, amount=amount)


def part_paid(db):
    """A new fee of Rs 4,000 with Rs 2,500 paid. Returns the charge and the payment."""
    charge, payment = add_charge(db, 4000), add_payment(db, 2500)
    allocate(db, payment, charge, 2500)
    return charge, payment


ADD_MEMBERSHIP = (
    "insert into memberships (gym_id, member_id, plan_id, starts_on, expires_on, agreed_fee,"
    " import_batch_id) values (:gym, :member, :plan, :start, :end, 4000, :batch)"
)


def membership(start, end, member=MEMBER_2, batch=None):
    return {"gym": GYM, "member": member, "plan": PLAN, "start": start, "end": end, "batch": batch}


# ---------- Change 1: superadmin flag ----------


@pytest.mark.parametrize("person", ["owner", "staff", "coach_user", "member_user"])
def test_gym_user_cannot_make_or_touch_a_superadmin(db, person):
    db.act_as(person)
    db.refused(
        "insert into users (full_name, email, is_superadmin) values ('X', 'x@example.com', true)",
        "permission denied",
    )
    db.refused("update users set is_superadmin = true", "permission denied")
    db.refused("update users set is_superadmin = false", "permission denied")
    edited = db.run("update users set full_name = 'X' where id = :id", id=seed_id("superadmin"))
    assert edited.rowcount == 0


@pytest.mark.parametrize("person", ["owner", "staff", "coach_user", "member_user"])
def test_a_contact_number_can_only_be_set_on_your_own_login(db, person):
    db.act_as(person)
    edited = db.run("update users set contact_phone = '+923007654321'")
    assert edited.rowcount == 1


def test_owner_cannot_link_the_superadmin_to_a_gym(db):
    db.act_as("owner")
    db.refused(
        "insert into gym_users (gym_id, user_id, role) values (:gym, :user, 'staff')",
        "row-level security",
        gym=GYM,
        user=seed_id("superadmin"),
    )


def test_owner_can_add_staff_but_not_another_owner(db):
    db.act_as("owner")
    user = uuid4()
    db.run("insert into users (id, full_name, email) values (:u, 'New', 'new@example.com')", u=user)
    sql = "insert into gym_users (gym_id, user_id, role) values (:gym, :user, :role)"
    db.refused(sql, "row-level security", gym=GYM, user=user, role="owner")
    db.run(sql, gym=GYM, user=user, role="staff")
    assert db.value("select full_name from users where id = :u", u=user) == "New"


# ---------- Change 2: allocations ----------


def test_allocation_must_stay_with_one_member(db):
    db.act_as("staff")
    payment, charge = add_payment(db, member=MEMBER_2), add_charge(db, member=MEMBER)
    db.refused(ALLOCATE, "different members", gym=GYM, payment=payment, charge=charge, amount=100)


def test_allocations_cannot_exceed_the_payment(db):
    db.act_as("staff")
    payment = add_payment(db, 1000)
    allocate(db, payment, add_charge(db, 5000), 700)
    other = add_charge(db, 5000)
    db.refused(ALLOCATE, "exceed the payment", gym=GYM, payment=payment, charge=other, amount=301)
    allocate(db, payment, other, 300)


def test_allocations_cannot_exceed_the_discounted_charge(db):
    db.act_as("owner")
    charge = add_charge(db, 1000, discount=200)
    payment = add_payment(db, 5000)
    db.refused(ALLOCATE, "exceed the charge", gym=GYM, payment=payment, charge=charge, amount=801)
    allocate(db, payment, charge, 800)


def test_voided_payment_does_not_count_towards_a_charge(db):
    db.act_as("owner")
    charge, first, second = add_charge(db, 1000), add_payment(db, 1000), add_payment(db, 1000)
    allocate(db, first, charge, 1000)
    db.refused(ALLOCATE, "exceed the charge", gym=GYM, payment=second, charge=charge, amount=1)
    db.run("update payments set voided_at = now(), void_reason = 'Typo' where id = :p", p=first)
    db.refused(ALLOCATE, "is voided", gym=GYM, payment=first, charge=add_charge(db), amount=1)
    allocate(db, second, charge, 1000)


def test_discount_cannot_go_below_what_is_paid(db):
    db.act_as("owner")
    charge, _ = part_paid(db)
    sql = "update charges set discount_amount = :d, discount_reason = 'Friend' where id = :c"
    db.refused(sql, "already paid", d=1501, c=charge)
    db.run(sql, d=1500, c=charge)
    by = db.value("select discounted_by from charges where id = :c", c=charge)
    assert by == seed_id(f"{GYM_A}:owner")


def test_only_the_owner_gives_discounts(db):
    db.act_as("staff")
    charge = add_charge(db)
    db.refused(
        "insert into charges (gym_id, member_id, kind, amount, discount_amount, discount_reason,"
        " due_on) values (:gym, :member, 'membership', 100, 1, 'Friend', '2030-01-01')",
        "only the owner",
        gym=GYM,
        member=MEMBER,
    )
    sql = "update charges set discount_amount = 1, discount_reason = 'x' where id = :c"
    assert db.run(sql, c=charge).rowcount == 0


# ---------- Change 3: charges ----------

VOID_CHARGE = "update charges set voided_at = now(), void_reason = 'Mistake' where id = :c"


def test_charge_amount_member_and_row_are_permanent(db):
    db.act_as("owner")
    charge = add_charge(db)
    db.refused("update charges set amount = 1 where id = :c", "permission denied", c=charge)
    db.refused(
        "update charges set member_id = :m where id = :c", "permission denied", m=MEMBER_2, c=charge
    )
    db.refused("delete from charges where id = :c", "permission denied", c=charge)


def test_who_can_void_a_charge(db):
    db.act_as("staff")
    charge, second = add_charge(db), add_charge(db)
    assert db.run(VOID_CHARGE, c=charge).rowcount == 0
    db.act_as("superadmin")
    assert db.run(VOID_CHARGE, c=charge).rowcount == 0
    db.run("update gyms set support_access_until = now() + interval '1 hour' where id = :g", g=GYM)
    assert db.run(VOID_CHARGE, c=charge).rowcount == 1
    db.act_as("owner")
    assert db.run(VOID_CHARGE, c=second).rowcount == 1
    by = db.value("select voided_by from charges where id = :c", c=second)
    assert by == seed_id(f"{GYM_A}:owner")
    db.refused(VOID_CHARGE, "voided charge cannot be changed", c=second)


def test_charge_with_a_valid_payment_cannot_be_voided(db):
    db.act_as("owner")
    charge, payment = part_paid(db)
    db.refused(VOID_CHARGE, "valid payment", c=charge)
    db.run("update payments set voided_at = now(), void_reason = 'Typo' where id = :p", p=payment)
    assert db.run(VOID_CHARGE, c=charge).rowcount == 1


# ---------- Change 4: memberships ----------


def test_memberships_cannot_overlap_unless_cancelled(db):
    db.act_as("staff")
    db.run(ADD_MEMBERSHIP, **membership("2030-01-01", "2030-01-31"))
    db.refused(ADD_MEMBERSHIP, "memberships_no_overlap", **membership("2030-01-31", "2030-02-28"))
    db.run(ADD_MEMBERSHIP, **membership("2030-02-01", "2030-02-28"))
    db.run(
        "update memberships set cancelled_at = now(), cancel_reason = 'Moved'"
        " where member_id = :m and starts_on = '2030-01-01'",
        m=MEMBER_2,
    )
    db.run(ADD_MEMBERSHIP, **membership("2030-01-01", "2030-01-31"))
    by = db.value("select cancelled_by from memberships where cancelled_at is not null")
    assert by == seed_id(f"{GYM_A}:staff")


# ---------- Change 5: import undo ----------


@pytest.fixture
def imported(db):
    """A confirmed import of one member with a membership, a charge and a payment."""
    db.act_as("superadmin")
    db.run("update gyms set support_access_until = now() + interval '1 hour' where id = :g", g=GYM)
    batch, member = uuid4(), uuid4()
    db.run(
        "insert into import_batches (id, gym_id, file_name, status)"
        " values (:b, :g, 'x', 'imported')",
        b=batch, g=GYM,
    )  # fmt: skip
    db.run(
        "insert into members (id, gym_id, branch_id, full_name, phone, joined_on, import_batch_id)"
        " values (:m, :g, :br, 'Imported', '+923009999999', '2026-01-01', :b)",
        m=member, g=GYM, br=BRANCH, b=batch,
    )  # fmt: skip
    db.run(ADD_MEMBERSHIP, **membership("2030-01-01", "2030-01-31", member, batch))
    charge = add_charge(db, 1000, member, batch)
    allocate(db, add_payment(db, 400, member, batch), charge, 400)
    return batch, member, charge


UNDO = "select app.undo_import(:g, :b)"


def test_import_undo(db, imported):
    batch, member, charge = imported
    db.run(UNDO, g=GYM, b=batch)
    done = db.run(
        "select (select bool_and(voided_at is not null) from payments where import_batch_id = :b),"
        " (select bool_and(voided_at is not null) from charges where import_batch_id = :b),"
        " (select bool_and(cancelled_at is not null) from memberships where import_batch_id = :b),"
        " (select bool_and(archived_at is not null) from members where import_batch_id = :b),"
        " (select status = 'undone' from import_batches where id = :b)",
        b=batch,
    ).one()
    assert all(done)


def test_import_undo_is_refused_after_an_edit(db, imported):
    batch, member, _ = imported
    db.act_as("staff")
    db.run("update members set full_name = 'Fixed' where id = :m", m=member)
    db.act_as("superadmin")
    db.refused(UNDO, "changed or used after the import: Fixed", g=GYM, b=batch)


def test_import_undo_is_refused_after_a_payment(db, imported):
    batch, member, charge = imported
    db.act_as("staff")
    allocate(db, add_payment(db, 100, member), charge, 100)
    db.act_as("superadmin")
    db.refused(UNDO, "changed or used after the import: Imported", g=GYM, b=batch)


# ---------- Change 6: support access ----------


def test_support_access_opens_expires_and_is_logged(db):
    count = "select count(*) from members where gym_id = :g"
    entries = "select action, actor_user_id from audit_log where action like 'support%'"
    set_until = "update gyms set support_access_until = now() + cast(:t as interval) where id = :g"
    db.act_as("owner")
    db.refused(set_until, "only the superadmin", t="1 hour", g=GYM)
    db.run(
        "insert into members (gym_id, branch_id, full_name, phone, joined_on)"
        " values (:gym, :branch, 'Test Person', '+923110000000', '2026-01-01')",
        gym=GYM, branch=BRANCH,
    )  # fmt: skip
    members = db.value(count, g=GYM)
    assert members >= 1
    db.act_as("superadmin")
    db.run(set_until, t="-1 second", g=GYM)  # closed, whatever it was before
    db.act_as("owner")
    earlier = db.value("select coalesce(max(id), 0) from audit_log")
    db.act_as("superadmin")
    assert db.value(count, g=GYM) == 0
    db.run(set_until, t="1 hour", g=GYM)
    assert db.value(count, g=GYM) == members
    db.run(set_until, t="-1 second", g=GYM)
    assert db.value(count, g=GYM) == 0
    db.act_as("owner")
    new = db.run(entries + " and id > :earlier order by id", earlier=earlier).all()
    superadmin = seed_id("superadmin")
    assert [tuple(e) for e in new] == [
        ("support_access_opened", superadmin),
        ("support_access_closed", superadmin),
    ]


# ---------- Change 7: coach profile ----------


@pytest.mark.parametrize("person", ["owner", "staff"])
def test_owner_or_staff_can_have_a_coach_profile(db, person):
    db.act_as("owner")
    db.run(
        "insert into coaches (gym_id, branch_id, user_id, display_name, coach_type)"
        " values (:g, :b, :u, 'Also a coach', 'general')",
        g=GYM, b=BRANCH, u=seed_id(f"{GYM_A}:{person}"),
    )  # fmt: skip


# ---------- Change 8: audit log ----------


def test_audit_actor_is_always_the_signed_in_user(db):
    db.act_as("staff")
    sql = (
        "insert into audit_log (gym_id, actor_user_id, action, entity_type)"
        " values (:g, :a, 'x', 'y')"
    )
    db.refused(sql, "only name the signed-in user", g=GYM, a=seed_id(f"{GYM_A}:owner"))
    db.run(sql, g=GYM, a=None)
    db.act_as("owner")
    actor = db.value("select actor_user_id from audit_log where action = 'x'")
    assert actor == seed_id(f"{GYM_A}:staff")


@pytest.mark.parametrize("person", ["owner", "superadmin"])
def test_audit_log_is_append_only(db, person):
    db.act_as(person)
    db.refused("update audit_log set action = 'x'", "permission denied")
    db.refused("delete from audit_log", "permission denied")


@pytest.mark.parametrize("person", ["owner", "staff", "coach_user", "member_user", "superadmin"])
def test_nobody_can_run_the_audit_cleanup(db, person):
    db.act_as(person)
    db.run("select set_config('app.audit_cleanup', 'on', true)")
    db.refused("select app.delete_old_audit_entries()", "permission denied")
    db.refused("delete from audit_log", "permission denied")


def test_audit_entries_older_than_a_day_are_gone(db):
    """The database deletes them every hour, so the oldest entry is at most 25 hours old."""
    db.act_as("superadmin")
    late = "select count(*) from audit_log where created_at < now() - interval '25 hours 5 minutes'"
    assert db.value("select count(*) from audit_log") > 0
    assert db.value(late) == 0


# ---------- Payments, slugs and bookings ----------


def test_payment_can_only_be_voided_once_by_the_owner(db):
    void = "update payments set voided_at = now(), void_reason = 'Typo' where id = :p"
    db.act_as("staff")
    payment = add_payment(db)
    assert db.run(void, p=payment).rowcount == 0
    db.act_as("owner")
    db.refused("update payments set amount = 1 where id = :p", "permission denied", p=payment)
    db.refused("delete from payments where id = :p", "permission denied", p=payment)
    db.refused("update payments set voided_at = now() where id = :p", "check constraint", p=payment)
    db.run(void, p=payment)
    db.refused(void, "only be voided, once", p=payment)


def test_retried_payment_is_recorded_once(db):
    db.act_as("staff")
    payment = {"gym": GYM, "branch": BRANCH, "member": MEMBER, "amount": 5, "batch": None}
    key = uuid4()
    db.run(ADD_PAYMENT, id=uuid4(), key=key, **payment)
    db.refused(ADD_PAYMENT, "duplicate key", id=uuid4(), key=key, **payment)


def test_slugs_are_unique_and_permanent(db):
    db.act_as("superadmin")
    names = ["Iron House", "Iron  House!", "Admin", "جم", "Set Password"]
    for name in names:
        db.run("insert into gyms (name, slug) values (:n, 'ignored')", n=name)
    slugs = [
        db.value("select slug from gyms where name = :n order by created_at desc, slug desc", n=n)
        for n in names
    ]
    assert slugs == ["iron-house-2", "iron-house-3", "admin-2", "gym", "set-password-2"]
    db.refused("update gyms set slug = 'new' where id = :g", "permission denied", g=GYM)
    db.run("update gyms set name = 'Renamed' where id = :g", g=GYM)
    assert db.value("select slug from gyms where id = :g", g=GYM) == "iron-house"


def test_overlapping_bookings_are_refused(db):
    other_coach = uuid4()
    db.act_as("owner")
    db.run(
        "insert into coaches (id, gym_id, branch_id, display_name, coach_type)"
        " values (:c, :g, :b, 'Second', 'general')",
        c=other_coach, g=GYM, b=BRANCH,
    )  # fmt: skip
    # Where training is included, no approval is needed.
    db.run("update gym_settings set pt_fee_mode = 'included' where gym_id = :g", g=GYM)
    db.act_as("staff")
    sql = (
        "insert into sessions (gym_id, branch_id, coach_id, member_id, starts_at, ends_at)"
        " values (:g, :b, :c, :m, :s, :e)"
    )
    slot = {"g": GYM, "b": BRANCH, "s": "2030-01-01 10:00+05", "e": "2030-01-01 11:00+05"}
    db.refused(sql, "no membership on this day", c=COACH, m=MEMBER, **slot)
    for member in (MEMBER, MEMBER_2):
        db.run(ADD_MEMBERSHIP, **membership("2030-01-01", "2030-01-31", member))
    late = {**slot, "s": "2030-01-01 10:30+05", "e": "2030-01-01 11:30+05"}
    after = {**slot, "s": "2030-01-01 11:00+05", "e": "2030-01-01 12:00+05"}
    db.run(sql, c=COACH, m=MEMBER, **slot)
    db.refused(sql, "sessions_coach_no_overlap", c=COACH, m=MEMBER_2, **late)
    db.refused(sql, "sessions_member_no_overlap", c=other_coach, m=MEMBER, **late)
    db.run(sql, c=COACH, m=MEMBER_2, **after)
    db.run(
        "select app.cancel_sessions(id, null, null) from sessions where starts_at = :s", s=slot["s"]
    )
    db.run(sql, c=COACH, m=MEMBER_2, **slot)

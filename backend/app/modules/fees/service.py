"""Memberships, charges and payments. The rules here are the gym's money rules."""

from datetime import date, timedelta
from uuid import UUID

from app.core.errors import AppError
from app.core.tenancy import Context
from app.core.values import last_day, today
from app.modules.whatsapp import messages


def lock_member(ctx: Context, member_id: UUID) -> dict:
    """Makes money actions on one member wait for each other, so none can run twice at once."""
    return ctx.one(
        "select id, branch_id from members where gym_id = :gym and id = :id"
        " and archived_at is null for no key update",
        "This member was not found.",
        id=member_id,
    )


def next_start(latest: dict | None, grace_days: int, rule: str, day: date) -> date:
    """When a renewal begins.

    Before expiry it always continues from the old expiry. Within grace that depends on the gym's
    rule. After grace it starts on the payment date.
    """
    if not latest:
        return day
    expiry = latest["expires_on"]
    if expiry >= day:
        return expiry + timedelta(days=1)
    in_grace = expiry + timedelta(days=grace_days) >= day
    if in_grace and rule == "from_expiry_within_grace":
        return expiry + timedelta(days=1)
    return day


def renewal_start(ctx: Context, member_id: UUID) -> date:
    row = ctx.one(
        "select s.grace_days, s.renewal_rule, m.expires_on from gym_settings s"
        " left join lateral (select max(expires_on) as expires_on from memberships"
        "   where gym_id = :gym and member_id = :id and cancelled_at is null) m on true"
        " where s.gym_id = :gym",
        id=member_id,
    )
    latest = row if row["expires_on"] else None
    return next_start(latest, row["grace_days"], row["renewal_rule"], today())


def add_charge(
    ctx: Context,
    member_id: UUID,
    kind: str,
    amount: int,
    due_on: date,
    membership_id: UUID | None = None,
    description: str | None = None,
    discount: int = 0,
    discount_reason: str | None = None,
    key: UUID | None = None,
) -> UUID:
    if discount > amount:
        raise AppError(422, "The discount is more than the fee.")
    if discount and ctx.role != "owner":
        raise AppError(403, "Only the owner can give a discount.")
    if discount and not discount_reason:
        raise AppError(422, "Give a reason for the discount.")
    charge_id = ctx.value(
        "insert into charges (id, gym_id, member_id, membership_id, kind, description, amount,"
        " discount_amount, discount_reason, due_on)"
        " values (coalesce(:key, gen_random_uuid()), :gym, :member, :membership, :kind,"
        " :description, :amount, :discount, :reason, :due) returning id",
        key=key,
        member=member_id,
        membership=membership_id,
        kind=kind,
        description=description,
        amount=amount,
        discount=discount,
        reason=discount_reason if discount else None,
        due=due_on,
    )
    if discount:
        ctx.audit("discount_given", "charge", charge_id, amount=discount, reason=discount_reason)
    return charge_id


def add_membership(
    ctx: Context,
    key: UUID,
    member_id: UUID,
    plan_id: UUID,
    starts_on: date | None = None,
    with_admission: bool = False,
    discount: int = 0,
    discount_reason: str | None = None,
) -> dict:
    """Adds a membership and its charges. The key becomes its id, so a retry cannot add a second."""
    plan = ctx.one(
        "select * from plans where gym_id = :gym and id = :id and archived_at is null",
        "Choose an active plan.",
        id=plan_id,
    )
    starts_on = starts_on or renewal_start(ctx, member_id)
    if abs((starts_on - today()).days) > 366:
        raise AppError(422, "The start date must be within a year of today.")
    membership = {
        "id": key,
        "starts_on": starts_on,
        "expires_on": last_day(starts_on, plan["duration_value"], plan["duration_unit"]),
    }
    ctx.run(
        "insert into memberships (id, gym_id, member_id, plan_id, starts_on, expires_on,"
        " agreed_fee) values (:id, :gym, :member, :plan, :starts_on, :expires_on, :fee)",
        member=member_id,
        plan=plan_id,
        fee=plan["fee"],
        **membership,
    )
    if plan["fee"]:
        add_charge(
            ctx,
            member_id,
            "membership",
            plan["fee"],
            starts_on,
            key,
            plan["name"],
            discount,
            discount_reason,
        )
    elif discount:
        raise AppError(422, "The discount is more than the fee.")
    if with_admission and plan["admission_fee"]:
        add_charge(ctx, member_id, "admission", plan["admission_fee"], starts_on, key)
    ctx.audit("membership_added", "membership", key, starts_on=str(starts_on), plan_id=plan_id)
    return membership


def amount_owed(ctx: Context, member_id: UUID) -> int:
    return ctx.value(
        "select coalesce(sum(owed), 0) from open_charges where gym_id = :gym and member_id = :id",
        id=member_id,
    )


def record_payment(ctx: Context, member: dict, amount: int, key: UUID) -> UUID:
    """Takes cash and puts it towards the oldest dues first. The member must be locked."""
    done = ctx.first(
        "select id, member_id, amount from payments where gym_id = :gym and idempotency_key = :key",
        key=key,
    )
    if done:
        if (done["member_id"], done["amount"]) != (member["id"], amount):
            raise AppError(409, "This payment was already recorded with other details.")
        return done["id"]
    owed = amount_owed(ctx, member["id"])
    if amount > owed:
        raise AppError(409, f"The member owes Rs {owed:,}, so a payment cannot be more than that.")
    payment = ctx.first(
        "insert into payments (gym_id, branch_id, member_id, amount, idempotency_key, received_by)"
        " values (:gym, :branch, :member, :amount, :key, :user) returning id, receipt_no",
        branch=member["branch_id"],
        member=member["id"],
        amount=amount,
        key=key,
        user=ctx.user_id,
    )
    ctx.run(
        """
        insert into payment_allocations (gym_id, payment_id, charge_id, amount)
        select :gym, :payment, id, least(owed, :amount - before) from (
          select id, owed, coalesce(sum(owed) over (
            order by due_on, created_at, id rows between unbounded preceding and 1 preceding
          ), 0) as before
          from open_charges where gym_id = :gym and member_id = :member and owed > 0
        ) oldest_first
        where before < :amount
        """,
        payment=payment["id"],
        member=member["id"],
        amount=amount,
    )
    messages.queue_receipt(ctx, payment["id"])
    ctx.audit("payment_recorded", "payment", payment["id"], amount=amount)
    return payment["id"]


def shift_memberships(ctx: Context, membership: dict, days: int) -> None:
    """Moves a membership's end, and every later membership, by some days."""
    ctx.run(
        "update memberships set expires_on = expires_on + cast(:days as int),"
        " starts_on = case when id = :id then starts_on else starts_on + cast(:days as int) end"
        " where gym_id = :gym and member_id = :member and cancelled_at is null"
        " and starts_on >= :starts_on",
        days=days,
        id=membership["id"],
        member=membership["member_id"],
        starts_on=membership["starts_on"],
    )


def find_membership(ctx: Context, membership_id: UUID) -> dict:
    read = "select * from memberships where gym_id = :gym and id = :id"
    lock_member(ctx, ctx.one(read, id=membership_id)["member_id"])
    membership = ctx.one(read, id=membership_id)  # someone else may have changed it until now
    if membership["cancelled_at"]:
        raise AppError(409, "This membership is cancelled.")
    return membership


def freeze(
    ctx: Context,
    membership_id: UUID,
    starts_on: date,
    ends_on: date,
    reason: str | None,
    sessions: int | None = None,
):
    """ "sessions" is how many the person was told will be cancelled. No replacement is owed."""
    membership = find_membership(ctx, membership_id)
    if starts_on < today():
        raise AppError(422, "A freeze can start today or later.")
    if ends_on < starts_on:
        raise AppError(422, "The freeze must end after it starts.")
    if not membership["starts_on"] <= starts_on <= membership["expires_on"]:
        raise AppError(422, "The freeze must start while the membership is running.")
    if (ends_on - starts_on).days > 366:
        raise AppError(422, "Check the end date: it is more than a year away.")
    days = (ends_on - starts_on).days + 1
    freeze_id = ctx.value(
        "insert into freezes (gym_id, membership_id, starts_on, ends_on, reason)"
        " values (:gym, :id, :starts_on, :ends_on, :reason) returning id",
        id=membership_id,
        starts_on=starts_on,
        ends_on=ends_on,
        reason=reason,
    )
    shift_memberships(ctx, membership, days)
    released = ctx.value(
        "select app.release_sessions(:member, null, :starts_on, :ends_on)",
        member=membership["member_id"],
        starts_on=starts_on,
        ends_on=ends_on,
    )
    if sessions is not None and released > sessions:
        raise AppError(409, "More sessions were just booked on these days. Check again.")
    ctx.audit("membership_frozen", "membership", membership_id, freeze_id=freeze_id, days=days)
    return {"days": days, "released_sessions": released}


def end_freeze(ctx: Context, freeze_id: UUID) -> int:
    """Ends a freeze today, or cancels one that has not started. Returns the days given back."""
    read = "select * from freezes where gym_id = :gym and id = :id"
    membership = find_membership(ctx, ctx.one(read, id=freeze_id)["membership_id"])
    found = ctx.one(read, id=freeze_id)  # after the lock, so two people cannot both end it
    day = today()
    if found["cancelled_at"] or found["ends_on"] < day:
        raise AppError(409, "This freeze is already over.")
    if found["starts_on"] >= day:
        unused = (found["ends_on"] - found["starts_on"]).days + 1
        ctx.run(
            "update freezes set cancelled_at = now() where gym_id = :gym and id = :id", id=freeze_id
        )
    else:
        unused = (found["ends_on"] - day).days + 1
        ctx.run(
            "update freezes set ends_on = :end where gym_id = :gym and id = :id",
            id=freeze_id,
            end=day - timedelta(days=1),
        )
    shift_memberships(ctx, membership, -unused)
    ctx.audit("freeze_ended", "membership", membership["id"], days_given_back=unused)
    return unused

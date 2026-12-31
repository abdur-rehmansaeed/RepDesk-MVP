"""Reading members. Shared by the desk, the member portal and support access."""

from uuid import UUID

from app.core.tenancy import Context
from app.core.values import normalise_phone

PAGE = 50

# Not all of these are a status, but each is a list people open.
FILTERS = {
    "all": "status <> 'archived'",
    # Their membership is running, as in the superadmin's count.
    "active": "status in ('active', 'expiring', 'frozen')",
    "owing": "status <> 'archived' and balance > 0",
    "overdue": "status <> 'archived' and overdue > 0",
    "archived": "status = 'archived'",
    "leftowing": "status = 'archived' and balance > 0",
}


def find(ctx: Context, search: str, status: str, page: int) -> dict:
    where = FILTERS.get(status, "status = :status")
    params = {"status": status} if status not in FILTERS else {}
    if search:
        digits = normalise_phone(search) or "".join(c for c in search if c.isdigit()).lstrip("0")
        where += " and (full_name ilike :name"
        params["name"] = f"%{escape_like(search)}%"
        if len(digits) >= 3:
            where += " or phone like :digits"
            params["digits"] = f"%{digits}%"
        where += ")"
    rows = ctx.all(
        f"select *, count(*) over () as total from member_overview"
        f" where gym_id = :gym and {where}"
        " order by lower(full_name), id limit :size offset :skip",
        size=PAGE,
        skip=(page - 1) * PAGE,
        **params,
    )
    return {"total": rows[0]["total"] if rows else 0, "page_size": PAGE, "items": rows}


def escape_like(value: str) -> str:
    for char in ("\\", "%", "_"):
        value = value.replace(char, f"\\{char}")
    return value


def profile(ctx: Context, member_id: UUID) -> dict:
    """A member with their memberships, freezes, charges and payments."""
    member = ctx.one(
        "select * from member_overview where gym_id = :gym and id = :id",
        "This member was not found.",
        id=member_id,
    )
    history = ctx.one(
        """
        select
          (select updated_at from members where gym_id = :gym and id = :id) as updated_at,
          (select count(*) from sessions where gym_id = :gym and member_id = :id
            and status = 'booked' and starts_at > now()) as coming_sessions,
          (select coalesce(jsonb_agg(to_jsonb(x) order by x.starts_on desc), '[]') from (
            select ms.id, ms.starts_on, ms.expires_on, ms.agreed_fee, ms.cancelled_at,
              ms.cancel_reason, p.name as plan_name
            from memberships ms join plans p on p.gym_id = ms.gym_id and p.id = ms.plan_id
            where ms.gym_id = :gym and ms.member_id = :id) x) as memberships,
          (select coalesce(jsonb_agg(to_jsonb(x) order by x.starts_on desc), '[]') from (
            select f.id, f.membership_id, f.starts_on, f.ends_on, f.reason
            from freezes f join memberships ms on ms.gym_id = f.gym_id and ms.id = f.membership_id
            where f.gym_id = :gym and ms.member_id = :id and f.cancelled_at is null
              and ms.cancelled_at is null) x) as freezes,
          (select coalesce(jsonb_agg(to_jsonb(x) order by x.due_on desc, x.created_at desc), '[]')
            from (
            select c.id, c.kind, c.description, c.amount, c.discount_amount, c.discount_reason,
              c.discounted_at, c.due_on, c.voided_at, c.void_reason, c.created_at,
              coalesce(o.paid, 0) as paid, coalesce(o.owed, 0) as owed
            from charges c left join open_charges o on o.gym_id = c.gym_id and o.id = c.id
            where c.gym_id = :gym and c.member_id = :id) x) as charges,
          (select coalesce(jsonb_agg(to_jsonb(x) order by x.receipt_no desc), '[]') from (
            select p.id, p.receipt_no, p.amount, p.received_at, p.voided_at, p.void_reason,
              p.import_batch_id is not null as imported
            from payments p where p.gym_id = :gym and p.member_id = :id) x) as payments
        """,
        id=member_id,
    )
    return member | history

"""Finds the reminders due today. The unique key means a member never gets the same one twice."""

from sqlalchemy import text

from app.worker import db

# A rule fires on its day, from its send time until the gym stops sending for the day.
RULES = """
    select r.*, g.name as gym_name from reminder_rules r
    join gyms g on g.id = r.gym_id and g.status = 'active'
    join gym_settings s on s.gym_id = r.gym_id
    join whatsapp_accounts w on w.gym_id = r.gym_id and w.disconnected_at is null
    where r.is_on
      and (now() at time zone 'Asia/Karachi')::time >= greatest(r.send_time, s.send_from)
      and (now() at time zone 'Asia/Karachi')::time < s.send_until
"""

SHOW_DATE = "to_char({}, 'FMDD Mon YYYY')"
SHOW_MONEY = "to_char({}, 'FM99,999,999')"

# Frozen, archived and already renewed members are left out by the status and the latest expiry.
EXPIRY = f"""
    insert into outbox (gym_id, member_id, template_id, to_phone, purpose, params, dedupe_key)
    select m.gym_id, m.id, t.id, m.phone, t.purpose,
      jsonb_build_object('values', jsonb_build_array(
        m.full_name, m.plan_name, r.gym_name, {SHOW_DATE.format("m.expires_on")})),
      'expiry:' || m.membership_id || ':' || m.expires_on || ':' || r.offset_days
    from ({RULES}) r
    join member_overview m on m.gym_id = r.gym_id and m.can_message
      and m.expires_on + r.offset_days = app.today()
      and m.status in ('active', 'expiring', 'grace', 'expired')
    join message_templates t on t.gym_id = r.gym_id and t.language = 'en' and t.purpose =
      case when r.offset_days < 0 then 'before_expiry'
           when r.offset_days = 0 then 'on_expiry' else 'after_expiry' end
    where r.trigger = 'expiry'
    on conflict (gym_id, dedupe_key) do nothing
"""

# One message for each member and due date, even if several fees were due that day.
DUES = f"""
    insert into outbox (gym_id, member_id, template_id, to_phone, purpose, params, dedupe_key)
    select m.gym_id, m.id, t.id, m.phone, t.purpose,
      jsonb_build_object('values', jsonb_build_array(
        m.full_name, {SHOW_MONEY.format("o.owed")}, r.gym_name, {SHOW_DATE.format("o.due_on")})),
      'dues:' || m.id || ':' || o.due_on || ':' || r.offset_days
    from ({RULES}) r
    join (select gym_id, member_id, due_on, sum(owed) as owed, sum(paid) as paid
          from open_charges where owed > 0 group by 1, 2, 3) o
      on o.gym_id = r.gym_id and o.due_on + r.offset_days = app.today()
      and (o.paid > 0) = (r.trigger = 'partial_dues')
    join member_overview m on m.gym_id = r.gym_id and m.id = o.member_id and m.can_message
      and m.status <> 'frozen'
    join message_templates t
      on t.gym_id = r.gym_id and t.language = 'en' and t.purpose = r.trigger
    where r.trigger in ('overdue', 'partial_dues')
    on conflict (gym_id, dedupe_key) do nothing
"""

# Paying, renewing, freezing or opting out cancels a reminder that has not gone out yet.
# So does a day of waiting: an old reminder would be wrong.
STALE = """
    update outbox o set status = 'cancelled'
    from member_overview m
    where o.status in ('queued', 'held') and m.gym_id = o.gym_id and m.id = o.member_id
      and (not m.can_message
        or (o.purpose in ('before_expiry', 'on_expiry', 'after_expiry', 'overdue', 'partial_dues')
          and (o.created_at < now() - interval '24 hours' or m.status = 'frozen'))
        or (o.dedupe_key like 'expiry:%' and o.dedupe_key not like
          coalesce('expiry:' || m.membership_id || ':' || m.expires_on || ':%', 'no membership'))
        or (o.dedupe_key like 'dues:%' and m.balance = 0))
"""


def queue_reminders() -> int:
    with db.begin() as conn:
        return sum(conn.execute(text(statement)).rowcount for statement in (EXPIRY, DUES))


def cancel_stale() -> int:
    with db.begin() as conn:
        return conn.execute(text(STALE)).rowcount

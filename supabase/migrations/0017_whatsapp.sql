-- Stage 8: queueing and sending WhatsApp messages.

alter table public.message_templates drop constraint message_templates_purpose_check;
alter table public.message_templates add constraint message_templates_purpose_check check (purpose in
  ('welcome', 'password_reset', 'before_expiry', 'on_expiry', 'after_expiry', 'overdue', 'partial_dues', 'receipt'));

-- The owner says at confirmation whether the imported members agreed to WhatsApp messages.
alter table public.import_batches add column members_agreed boolean not null default false;
grant update (members_agreed) on public.import_batches to repdesk_api;

-- The worker finds the oldest waiting message and the messages of the last day.
create index outbox_sent on public.outbox (gym_id, sent_at) where sent_at is not null;

create or replace view public.member_overview with (security_invoker = on) as
select m.gym_id, m.id, m.user_id, m.full_name, m.phone, m.joined_on, m.archived_at, m.import_batch_id,
  m.whatsapp_consent_at, m.whatsapp_opted_out_at,
  latest.id as membership_id, latest.plan_id, plan.name as plan_name, plan.includes_pt,
  running.id as current_membership_id, latest.starts_on, latest.expires_on,
  frozen.ends_on as frozen_until,
  coalesce(dues.balance, 0)::integer as balance,
  coalesce(dues.overdue, 0)::integer as overdue,
  case
    when m.archived_at is not null then 'archived'
    when latest.id is null then 'none'
    when frozen.id is not null then 'frozen'
    when running.id is not null and latest.id <> running.id then 'active' -- already renewed
    when running.id is not null and latest.expires_on - app.today() <= 7 then 'expiring'
    when running.id is not null then 'active'
    when latest.starts_on > app.today() then 'upcoming'
    when latest.expires_on + s.grace_days >= app.today() then 'grace'
    else 'expired'
  end as status,
  m.archived_at is null and m.phone is not null and m.whatsapp_opted_out_at is null
    and (m.whatsapp_consent_at is not null or coalesce(batch.members_agreed, false)) as can_message
from public.members m
join public.gym_settings s on s.gym_id = m.gym_id
left join public.import_batches batch on batch.gym_id = m.gym_id and batch.id = m.import_batch_id
  and batch.status = 'confirmed'
left join lateral (
  select ms.id, ms.plan_id, ms.starts_on, ms.expires_on from public.memberships ms
  where ms.gym_id = m.gym_id and ms.member_id = m.id and ms.cancelled_at is null
  order by ms.expires_on desc limit 1
) latest on true
left join lateral (
  select ms.id from public.memberships ms
  where ms.gym_id = m.gym_id and ms.member_id = m.id and ms.cancelled_at is null
    and app.today() between ms.starts_on and ms.expires_on
) running on true
left join lateral (
  select f.id, f.ends_on from public.freezes f
  where f.gym_id = m.gym_id and f.membership_id = running.id and f.cancelled_at is null
    and app.today() between f.starts_on and f.ends_on
) frozen on true
left join public.plans plan on plan.gym_id = m.gym_id and plan.id = latest.plan_id
left join lateral (
  select sum(o.owed) as balance, sum(o.owed) filter (where o.due_on < app.today()) as overdue
  from public.open_charges o where o.gym_id = m.gym_id and o.member_id = m.id
) dues on true;

-- Staff need to see whether imported members agreed.
create policy staff_read on public.import_batches for select to repdesk_api
  using (gym_id = (select app.gym_for('staff')));

-- The gym's connection as its desk may see it: no ids, tokens or secrets.
create function app.whatsapp_status(p_gym uuid) returns text
language sql stable security definer set search_path = '' as $$
  select coalesce((
    select status from public.whatsapp_accounts where gym_id = p_gym
    order by (disconnected_at is null) desc, created_at desc limit 1), 'not_connected')
  where p_gym = app.gym_for('owner', 'staff')
$$;

-- Queues one message to a member. Says whether it was queued: not without consent, not twice for the
-- same key, and not for a gym that never connected WhatsApp. While disconnected it waits.
create function app.queue_message(
  p_member uuid, p_purpose text, p_params jsonb, p_key text, p_send_after timestamptz default now()
) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid := app.gym_for('owner', 'staff');
  target public.member_overview;
  template uuid;
  connection text;
begin
  select * into target from public.member_overview where gym_id = gym and id = p_member;
  if target.can_message is not true then
    return false;
  end if;
  select id into template from public.message_templates where gym_id = gym and purpose = p_purpose and language = 'en';
  select app.whatsapp_status(gym) into connection;
  if template is null or connection = 'not_connected' then
    return false;
  end if;
  insert into public.outbox (gym_id, member_id, template_id, to_phone, purpose, params, dedupe_key, send_after, status)
  values (gym, p_member, template, target.phone, p_purpose, p_params, p_key, p_send_after,
    case when connection = 'disconnected' then 'held' else 'queued' end)
  on conflict (gym_id, dedupe_key) do nothing;
  return found;
end $$;

create function app.retry_message(p_id uuid) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
begin
  update public.outbox set status = 'queued', attempts = 0, last_error = null, send_after = now()
    where id = p_id and gym_id = app.gym_for('owner', 'staff') and status = 'failed' and purpose <> 'test';
  return found;
end $$;

-- Disconnecting holds waiting messages. Reconnecting releases them, except those over a day old.
create function app.hold_messages(p_gym uuid, p_hold boolean) returns void
language plpgsql volatile security definer set search_path = '' as $$
begin
  if not app.is_superadmin() then
    raise exception 'superadmin only' using errcode = 'insufficient_privilege';
  end if;
  if p_hold then
    update public.outbox set status = 'held' where gym_id = p_gym and status = 'queued';
  else
    update public.outbox set status = case when created_at < now() - interval '24 hours' then 'cancelled' else 'queued' end
      where gym_id = p_gym and status = 'held';
  end if;
end $$;

create function app.add_test_message(p_gym uuid, p_phone text, p_wa_id text) returns void
language plpgsql volatile security definer set search_path = '' as $$
begin
  if not app.is_superadmin() then
    raise exception 'superadmin only' using errcode = 'insufficient_privilege';
  end if;
  insert into public.outbox (gym_id, to_phone, purpose, dedupe_key, status, attempts, wa_message_id, sent_at, is_free_reply)
  values (p_gym, p_phone, 'test', 'test:' || p_wa_id, 'sent', 1, p_wa_id, now(), false);
end $$;

create function app.test_message_status(p_gym uuid) returns text
language sql stable security definer set search_path = '' as $$
  select status from public.outbox where gym_id = p_gym and purpose = 'test' and app.is_superadmin()
  order by created_at desc limit 1
$$;

-- ---------- Webhook: Meta calls the API, so nobody is signed in ----------
-- The API checks the signature with the first function's answer before it calls the others.

create function app.webhook_secrets(p_connection uuid) returns table (app_secret bytea, verify_token text)
language sql stable security definer set search_path = '' as $$
  select m.app_secret_encrypted, a.verify_token
  from public.whatsapp_accounts a join public.meta_apps m on m.gym_id = a.gym_id and m.id = a.meta_app_id
  where a.id = p_connection
$$;

-- A delivery status. Statuses can arrive late or out of order, so they never go backwards.
create function app.record_status(p_connection uuid, p_wa_id text, p_status text, p_at timestamptz, p_error text)
returns void
language plpgsql volatile security definer set search_path = '' as $$
declare
  steps constant text[] := array['sending', 'sent', 'delivered', 'read'];
  message public.outbox;
begin
  update public.whatsapp_accounts set first_webhook_at = now() where id = p_connection and first_webhook_at is null;
  select o.* into message from public.outbox o
    join public.whatsapp_accounts a on a.gym_id = o.gym_id and a.id = p_connection
    where o.wa_message_id = p_wa_id for update of o;
  if not found or p_status not in ('sent', 'delivered', 'read', 'failed') then
    return;
  end if;
  insert into public.message_events (gym_id, outbox_id, status, occurred_at)
  values (message.gym_id, message.id, p_status, p_at) on conflict do nothing;
  if p_status = 'failed' then
    update public.outbox set status = 'failed', last_error = left(p_error, 300)
      where id = message.id and status in ('sending', 'sent');
  else
    update public.outbox set status = p_status
      where id = message.id and array_position(steps, status) < array_position(steps, p_status);
  end if;
end $$;

-- An incoming message. Returns what an automatic answer needs, or nothing if it was seen before.
create function app.record_inbound(p_connection uuid, p_from text, p_wa_id text, p_body text, p_at timestamptz)
returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid;
  answered boolean;
begin
  update public.whatsapp_accounts set first_webhook_at = coalesce(first_webhook_at, now())
    where id = p_connection and disconnected_at is null returning gym_id into gym;
  if gym is null then
    return null;
  end if;
  answered := exists (select 1 from public.outbox where gym_id = gym and to_phone = p_from
    and purpose = 'auto_reply' and created_at > now() - interval '24 hours');
  insert into public.inbound_messages (gym_id, account_id, member_id, from_phone, wa_message_id, body, received_at)
  values (gym, p_connection,
    (select id from public.members where gym_id = gym and phone = p_from and archived_at is null order by created_at limit 1),
    p_from, p_wa_id, left(p_body, 1000), p_at)
  on conflict (wa_message_id) do nothing;
  if not found then
    return null;
  end if;
  return jsonb_build_object(
    'answered', answered,
    'gym', (select jsonb_build_object('name', name, 'phone', phone) from public.gyms where id = gym),
    'members', (select coalesce(jsonb_agg(jsonb_build_object(
        'name', o.full_name, 'expires_on', o.expires_on, 'balance', o.balance,
        'receipt_no', p.receipt_no, 'receipt_amount', p.amount) order by o.full_name), '[]')
      from public.member_overview o
      left join lateral (select receipt_no, amount from public.payments
        where gym_id = gym and member_id = o.id and voided_at is null order by receipt_no desc limit 1) p on true
      where o.gym_id = gym and o.phone = p_from and o.archived_at is null));
end $$;

-- STOP and START, for every member of the gym on that number.
create function app.set_opt_out(p_connection uuid, p_phone text, p_out boolean) returns void
language sql volatile security definer set search_path = '' as $$
  update public.members set
    whatsapp_opted_out_at = case when p_out then now() end,
    whatsapp_consent_at = case when p_out then whatsapp_consent_at else coalesce(whatsapp_consent_at, now()) end
  where gym_id = (select gym_id from public.whatsapp_accounts where id = p_connection)
    and phone = p_phone and archived_at is null
$$;

create function app.queue_reply(p_connection uuid, p_phone text, p_purpose text, p_text text, p_wa_id text) returns void
language sql volatile security definer set search_path = '' as $$
  insert into public.outbox (gym_id, to_phone, purpose, params, dedupe_key)
  select gym_id, p_phone, p_purpose, jsonb_build_object('text', p_text), 'reply:' || p_wa_id
  from public.whatsapp_accounts where id = p_connection and disconnected_at is null
  on conflict (gym_id, dedupe_key) do nothing
$$;

revoke execute on function
  app.whatsapp_status(uuid), app.queue_message(uuid, text, jsonb, text, timestamptz), app.retry_message(uuid),
  app.hold_messages(uuid, boolean), app.add_test_message(uuid, text, text), app.test_message_status(uuid),
  app.webhook_secrets(uuid), app.record_status(uuid, text, text, timestamptz, text),
  app.record_inbound(uuid, text, text, text, timestamptz), app.set_opt_out(uuid, text, boolean),
  app.queue_reply(uuid, text, text, text, text) from public;
grant execute on function
  app.whatsapp_status(uuid), app.queue_message(uuid, text, jsonb, text, timestamptz), app.retry_message(uuid),
  app.hold_messages(uuid, boolean), app.add_test_message(uuid, text, text), app.test_message_status(uuid),
  app.webhook_secrets(uuid), app.record_status(uuid, text, text, timestamptz, text),
  app.record_inbound(uuid, text, text, text, timestamptz), app.set_opt_out(uuid, text, boolean),
  app.queue_reply(uuid, text, text, text, text) to repdesk_api;

-- ---------- What the worker may do ----------
grant execute on function app.record_status(uuid, text, text, timestamptz, text) to repdesk_worker;
grant select on public.members, public.memberships, public.freezes, public.plans, public.charges, public.payments,
  public.payment_allocations, public.import_batches, public.open_charges, public.member_overview,
  public.reminder_rules, public.message_templates, public.whatsapp_accounts, public.outbox to repdesk_worker;
grant select (gym_id, account_id, from_phone, received_at) on public.inbound_messages to repdesk_worker;
grant insert (gym_id, member_id, template_id, to_phone, purpose, params, dedupe_key, send_after) on public.outbox to repdesk_worker;
grant update (status, send_after, attempts, last_error, is_free_reply, wa_message_id, sent_at) on public.outbox to repdesk_worker;
grant update (status) on public.whatsapp_accounts to repdesk_worker;

do $$
declare t text;
begin
  foreach t in array array['members', 'memberships', 'freezes', 'plans', 'charges', 'payments', 'payment_allocations',
    'import_batches', 'reminder_rules', 'message_templates', 'whatsapp_accounts', 'outbox', 'inbound_messages'] loop
    execute format('create policy worker on public.%I for select to repdesk_worker using (true)', t);
  end loop;
end $$;
create policy worker_add on public.outbox for insert to repdesk_worker with check (true);
create policy worker_edit on public.outbox for update to repdesk_worker using (true) with check (true);
create policy worker_edit on public.whatsapp_accounts for update to repdesk_worker using (true)
  with check (status in ('connected', 'error'));

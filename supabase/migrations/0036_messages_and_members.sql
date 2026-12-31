-- Task 20, findings 8, 9, 28, 29, 32 and 40: sending a message again, a corrected join request, test messages in the
-- failed count, the owner's email, undoing an import, and the worker checking message templates.

-- ---------- Join requests ----------

-- A newer request with the same name and number replaces the one that waits. created_at moves too: it is when this
-- choice was sent, and the desk sends it back when approving, so nobody approves a choice they did not see.
create or replace function app.submit_signup(p_code text, p_plan uuid, p_name text, p_phone text, p_starts_on date) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
declare
  link public.signup_links;
  fee integer;
begin
  select l.* into link from public.signup_links l join public.gyms g on g.id = l.gym_id and g.status = 'active'
    where l.code = p_code and l.is_active;
  select p.fee + p.admission_fee into fee from public.plans p
    where p.gym_id = link.gym_id and p.id = p_plan and p.archived_at is null;
  if fee is null then
    return false;
  end if;
  if p_starts_on not between app.today() and app.today() + 30 then
    raise exception 'start date out of range' using errcode = 'check_violation';
  end if;
  perform pg_advisory_xact_lock(hashtext('signup:' || link.gym_id || p_phone));
  update public.signup_requests r set link_id = link.id, plan_id = p_plan, full_name = p_name, starts_on = p_starts_on,
      quoted_fee = fee, consent_at = clock_timestamp(), created_at = clock_timestamp(),
      expires_at = clock_timestamp() + interval '7 days'
    where r.gym_id = link.gym_id and r.phone = p_phone and lower(r.full_name) = lower(p_name)
      and r.status = 'pending' and r.expires_at > now();
  if not found then
    insert into public.signup_requests
      (gym_id, branch_id, link_id, plan_id, full_name, phone, starts_on, quoted_fee, consent_at, expires_at)
    values (link.gym_id, link.branch_id, link.id, p_plan, p_name, p_phone, p_starts_on, fee, now(), now() + interval '7 days');
  end if;
  return true;
end $$;

-- ---------- Messages ----------

-- A failed message can go out again on the day it was written, and never to someone who stopped messages. A reply has
-- no member, so the number is checked as well.
create function app.can_send_again(p_id uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.outbox o
    left join public.member_overview m on m.gym_id = o.gym_id and m.id = o.member_id
    where o.id = p_id and o.gym_id = app.gym_for('owner', 'staff') and o.status = 'failed' and o.purpose <> 'test'
      and app.local_day(o.created_at) = app.today() and (o.member_id is null or m.can_message)
      and not exists (select 1 from public.members x where x.gym_id = o.gym_id and x.phone = o.to_phone
        and x.archived_at is null and x.whatsapp_opted_out_at is not null))
$$;
revoke execute on function app.can_send_again(uuid) from public;
grant execute on function app.can_send_again(uuid) to repdesk_api;

create or replace function app.retry_message(p_id uuid) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
begin
  update public.outbox set status = 'queued', attempts = 0, last_error = null, send_after = now()
    where id = p_id and status = 'failed' and app.can_send_again(p_id);
  return found;
end $$;

-- A failed test message is not one of the gym's messages.
create or replace function app.platform_analytics(p_since timestamp with time zone) returns TABLE(gym_id uuid, name text, slug text, status text, members bigint, active_members bigint, connection text, quality_rating text, conversations bigint, sent bigint, free_replies bigint, failed bigint, waiting bigint, ai_tokens bigint)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not app.is_superadmin() then
    raise exception 'superadmin only' using errcode = 'insufficient_privilege';
  end if;
  return query
  select g.id, g.name, g.slug, g.status, coalesce(p.members, 0), coalesce(p.active, 0),
    coalesce(w.status, 'not_connected'), w.quality_rating, coalesce(i.conversations, 0),
    coalesce(o.sent, 0), coalesce(o.free, 0), coalesce(o.failed, 0), coalesce(o.waiting, 0), coalesce(c.tokens, 0)
  from public.gyms g
  left join (
    select m.gym_id, count(*) as members, count(*) filter (where exists (
      select 1 from public.memberships ms where ms.gym_id = m.gym_id and ms.member_id = m.id
        and ms.cancelled_at is null and app.today() between ms.starts_on and ms.expires_on)) as active
    from public.members m where m.archived_at is null group by m.gym_id
  ) p on p.gym_id = g.id
  left join lateral (
    select a.status, a.quality_rating from public.whatsapp_accounts a where a.gym_id = g.id
    order by (a.disconnected_at is null) desc, a.created_at desc limit 1
  ) w on true
  left join (
    select x.gym_id, count(*) as conversations from (
      select n.gym_id, n.received_at,
        lag(n.received_at) over (partition by n.gym_id, n.from_phone order by n.received_at) as before
      from public.inbound_messages n where n.received_at >= p_since - interval '1 day'
    ) x
    where x.received_at >= p_since and (x.before is null or x.received_at - x.before >= interval '24 hours')
    group by x.gym_id
  ) i on i.gym_id = g.id
  left join (
    select b.gym_id, count(*) filter (where b.sent_at >= p_since) as sent,
      count(*) filter (where b.sent_at >= p_since and b.is_free_reply) as free,
      count(*) filter (where b.status = 'failed' and b.purpose <> 'test' and b.created_at >= p_since) as failed,
      count(*) filter (where b.status in ('queued', 'held', 'sending')) as waiting
    from public.outbox b group by b.gym_id
  ) o on o.gym_id = g.id
  left join (
    select t.gym_id, sum(coalesce(t.input_tokens, 0) + coalesce(t.output_tokens, 0))::bigint as tokens
    from public.chat_messages t where t.created_at >= p_since group by t.gym_id
  ) c on c.gym_id = g.id
  order by lower(g.name);
end $$;

-- The worker saves what Meta decided about a template.
grant update (status, rejection_reason) on public.message_templates to repdesk_worker;
create policy worker_edit on public.message_templates for update to repdesk_worker using (true) with check (true);

-- ---------- The owner's email ----------

-- Returns their login, which has to change too.
create function app.change_owner_email(p_gym uuid, p_email text) returns uuid
language plpgsql volatile security definer set search_path = '' as $$
declare
  login uuid;
begin
  if not app.is_superadmin() then
    raise exception 'superadmin only' using errcode = 'insufficient_privilege';
  end if;
  update public.users set email = p_email
    where id = (select user_id from public.gym_users where gym_id = p_gym and role = 'owner' and is_active)
    returning auth_user_id into login;
  if not found then
    raise exception 'this gym has no owner' using errcode = 'restrict_violation';
  end if;
  return login;
end $$;
revoke execute on function app.change_owner_email(uuid, text) from public;
grant execute on function app.change_owner_email(uuid, text) to repdesk_api;

-- ---------- Undoing an import ----------

-- When something is in the way, it names the members.
create or replace function app.undo_import(p_gym uuid, p_batch uuid) returns void
language plpgsql set search_path = '' as $$
declare
  reason constant text := 'Import undone';
  names text[];
begin
  perform 1 from public.import_batches
    where gym_id = p_gym and id = p_batch and status in ('imported', 'confirmed') for update;
  if not found then
    raise exception 'this import cannot be undone' using errcode = 'restrict_violation';
  end if;
  perform 1 from public.members where gym_id = p_gym and import_batch_id = p_batch for update;
  perform 1 from public.memberships where gym_id = p_gym and import_batch_id = p_batch for update;
  perform 1 from public.payments where gym_id = p_gym and import_batch_id = p_batch for update;
  perform 1 from public.charges where gym_id = p_gym and import_batch_id = p_batch for update;

  select array_agg(m.full_name order by m.full_name) into names from public.members m
  where m.gym_id = p_gym and m.id in (
    -- Imported records that were edited since, and newer ones of these members.
    select id from public.members where gym_id = p_gym and import_batch_id = p_batch and updated_at <> created_at
    union select member_id from public.memberships where gym_id = p_gym and import_batch_id = p_batch and updated_at <> created_at
    union select member_id from public.payments where gym_id = p_gym and import_batch_id = p_batch and updated_at <> created_at
    union select member_id from public.charges where gym_id = p_gym and import_batch_id = p_batch and updated_at <> created_at
    union select x.member_id from (
      select member_id, import_batch_id from public.memberships where gym_id = p_gym
      union all select member_id, import_batch_id from public.payments where gym_id = p_gym
      union all select member_id, import_batch_id from public.charges where gym_id = p_gym) x
      join public.members i on i.gym_id = p_gym and i.id = x.member_id and i.import_batch_id = p_batch
      where x.import_batch_id is distinct from p_batch
    union select p.member_id from public.payment_allocations a
      join public.charges c on c.gym_id = a.gym_id and c.id = a.charge_id
      join public.payments p on p.gym_id = a.gym_id and p.id = a.payment_id
      where a.gym_id = p_gym and (c.import_batch_id = p_batch or p.import_batch_id = p_batch)
        and c.import_batch_id is distinct from p.import_batch_id);
  if names is not null then
    raise exception 'nothing was undone, because these members were changed or used after the import: %',
      array_to_string(names[1:10], ', ') || case when cardinality(names) > 10 then format(' and %s more', cardinality(names) - 10) else '' end
      using errcode = 'restrict_violation';
  end if;

  -- Payments first: a charge with a valid payment cannot be voided.
  update public.payments set voided_at = now(), void_reason = reason where gym_id = p_gym and import_batch_id = p_batch;
  update public.charges set voided_at = now(), void_reason = reason where gym_id = p_gym and import_batch_id = p_batch;
  update public.memberships set cancelled_at = now(), cancel_reason = reason where gym_id = p_gym and import_batch_id = p_batch;
  update public.members set archived_at = now() where gym_id = p_gym and import_batch_id = p_batch;
  update public.import_batches set status = 'undone', undone_at = now() where gym_id = p_gym and id = p_batch;
end $$;

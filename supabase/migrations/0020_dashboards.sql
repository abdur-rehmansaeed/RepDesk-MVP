-- Stage 12, and a correction to Stage 11: someone who renewed early could not book before the new
-- membership started. The first bookable day is now the start of the membership that is running.

create or replace function app.booking_state(p_member uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object('id', m.id, 'full_name', m.full_name, 'status', m.status,
    'starts_on', coalesce(running.starts_on, m.starts_on),
    'expires_on', m.expires_on, 'last_day', m.expires_on + s.grace_days,
    'includes_pt', coalesce(running.includes_pt, m.includes_pt, false),
    'overdue', m.overdue > 0 and s.block_booking_when_overdue)
  from public.member_overview m join public.gym_settings s on s.gym_id = m.gym_id
  left join lateral (
    select ms.starts_on, p.includes_pt from public.memberships ms
    join public.plans p on p.gym_id = ms.gym_id and p.id = ms.plan_id
    where ms.gym_id = m.gym_id and ms.id = m.current_membership_id
  ) running on true
  where m.gym_id = app.gym_id() and m.id = p_member
    and (app.gym_role() in ('owner', 'staff') or m.id = app.member_id()
      or (app.gym_role() = 'coach' and m.id in (select app.client_ids())))
$$;

-- One row per gym for the superadmin: members, message health and assistant use since the given moment.
-- It gives totals only, never a member's name, number or message.
-- A conversation starts with a message from a person who had not written in the 24 hours before it.
create function app.platform_analytics(p_since timestamptz) returns table (
  gym_id uuid, name text, slug text, status text, members bigint, active_members bigint, connection text,
  quality_rating text, conversations bigint, sent bigint, free_replies bigint, failed bigint, waiting bigint,
  ai_tokens bigint
)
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
      count(*) filter (where b.status = 'failed' and b.created_at >= p_since) as failed,
      count(*) filter (where b.status in ('queued', 'held', 'sending')) as waiting
    from public.outbox b group by b.gym_id
  ) o on o.gym_id = g.id
  left join (
    select t.gym_id, sum(coalesce(t.input_tokens, 0) + coalesce(t.output_tokens, 0))::bigint as tokens
    from public.chat_messages t where t.created_at >= p_since group by t.gym_id
  ) c on c.gym_id = g.id
  order by lower(g.name);
end $$;

revoke execute on function app.platform_analytics(timestamptz) from public;
grant execute on function app.platform_analytics(timestamptz) to repdesk_api;

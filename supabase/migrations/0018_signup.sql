-- Stage 9: the public signup page. Visitors have no login, so they reach only these two functions.

-- The gym's WhatsApp number as wa.me needs it, or nothing while it is not connected.
create function app.whatsapp_number(p_gym uuid) returns text
language sql stable security definer set search_path = '' as $$
  select nullif(regexp_replace(display_phone, '\D', '', 'g'), '') from public.whatsapp_accounts
  where gym_id = p_gym and disconnected_at is null
$$;

create function app.signup_page(p_code text) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object(
    'gym', g.name, 'slug', g.slug, 'has_logo', g.logo_path is not null,
    'address', g.address, 'phone', g.phone, 'whatsapp', app.whatsapp_number(g.id),
    'plans', (select coalesce(jsonb_agg(jsonb_build_object('id', p.id, 'name', p.name, 'fee', p.fee,
        'admission_fee', p.admission_fee, 'duration_value', p.duration_value, 'duration_unit', p.duration_unit)
        order by p.fee, p.name), '[]')
      from public.plans p where p.gym_id = g.id and p.archived_at is null))
  from public.signup_links l join public.gyms g on g.id = l.gym_id and g.status = 'active'
  where l.code = p_code and l.is_active
$$;

-- Sending the same form twice changes nothing. It never says whether the number is already known.
create function app.submit_signup(p_code text, p_plan uuid, p_name text, p_phone text, p_starts_on date) returns boolean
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
  insert into public.signup_requests
    (gym_id, branch_id, link_id, plan_id, full_name, phone, starts_on, quoted_fee, consent_at, expires_at)
  select link.gym_id, link.branch_id, link.id, p_plan, p_name, p_phone, p_starts_on, fee, now(), now() + interval '7 days'
  where not exists (select 1 from public.signup_requests r where r.gym_id = link.gym_id and r.phone = p_phone
    and lower(r.full_name) = lower(p_name) and r.status = 'pending' and r.expires_at > now());
  return true;
end $$;

revoke execute on function app.whatsapp_number(uuid), app.signup_page(text),
  app.submit_signup(text, uuid, text, text, date) from public;
grant execute on function app.whatsapp_number(uuid), app.signup_page(text),
  app.submit_signup(text, uuid, text, text, date) to repdesk_api;

-- The worker closes requests nobody approved in time.
grant select (id, status, expires_at), update (status) on public.signup_requests to repdesk_worker;
create policy worker on public.signup_requests for select to repdesk_worker using (true);
create policy worker_edit on public.signup_requests for update to repdesk_worker
  using (status = 'pending') with check (status = 'expired');

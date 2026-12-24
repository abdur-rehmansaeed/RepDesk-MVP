-- Stage 2: resolving the signed-in user, temporary passwords and request limits.

-- Counts attempts in a time window. Buckets hold hashes, never a phone, email or address.
create table public.rate_limits (
  bucket text primary key,
  hits integer not null,
  resets_at timestamptz not null
);
alter table public.rate_limits enable row level security;

create function app.rate_hit(p_bucket text, p_max integer, p_seconds integer) returns boolean
language sql volatile security definer set search_path = '' as $$
  insert into public.rate_limits as r (bucket, hits, resets_at)
  values (p_bucket, 1, clock_timestamp() + make_interval(secs => p_seconds))
  on conflict (bucket) do update set
    hits = case when r.resets_at <= clock_timestamp() then 1 else r.hits + 1 end,
    resets_at = case when r.resets_at <= clock_timestamp() then excluded.resets_at else r.resets_at end
  returning hits <= p_max
$$;

-- Takes back one hit, or all of them.
create function app.rate_undo(p_bucket text, p_all boolean default false) returns void
language sql volatile security definer set search_path = '' as $$
  update public.rate_limits set hits = case when p_all then 0 else greatest(hits - 1, 0) end
  where bucket = p_bucket
$$;

-- Turns a verified sign-in into a user, gym and role, and sets both for this transaction.
-- p_auth comes from the verified token. A gym user always gets their own gym, whatever was asked for;
-- "gym_matches" says whether the address asked for is that gym. Only the superadmin can name a gym.
create function app.start_request(p_auth uuid, p_slug text default null, p_gym uuid default null)
returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  u public.users;
  g public.gyms;
  gu public.gym_users;
begin
  select * into u from public.users where auth_user_id = p_auth;
  if not found then
    return null;
  end if;
  if u.is_superadmin then
    select * into g from public.gyms where id = p_gym;
  else
    select * into gu from public.gym_users where user_id = u.id order by is_active desc, created_at limit 1;
    select * into g from public.gyms where id = gu.gym_id;
  end if;
  perform set_config('app.user_id', u.id::text, true),
          set_config('app.gym_id', coalesce(g.id::text, ''), true);
  return jsonb_build_object(
    'user_id', u.id, 'full_name', u.full_name, 'email', u.email, 'phone', u.phone,
    'is_superadmin', u.is_superadmin,
    'must_change_password', u.must_change_password,
    'temp_password_expired', u.must_change_password and u.temp_password_expires_at < now(),
    'is_active', coalesce(gu.is_active, u.is_superadmin),
    'role', app.gym_role(),
    'gym_id', g.id, 'gym_name', g.name, 'gym_slug', g.slug, 'gym_status', g.status,
    'gym_matches', p_slug is null or p_slug = g.slug,
    'support_open', app.support_gym() is not null,
    'member_id', app.member_id(), 'coach_id', app.coach_id()
  );
end $$;

-- Marks a login as having a new temporary password, valid for 72 hours, and returns its sign-in id.
-- Staff reset members; the owner also resets staff and coaches; the superadmin resets owners.
-- p_auth links a sign-in to someone who has none yet.
create function app.issue_temp_password(p_user uuid, p_auth uuid default null) returns uuid
language plpgsql volatile security definer set search_path = '' as $$
declare
  target public.gym_users;
  result uuid;
begin
  select * into target from public.gym_users where user_id = p_user;
  if not coalesce(
       (target.role = 'owner' and app.is_superadmin())
    or (target.role in ('staff', 'coach', 'member') and target.gym_id = app.gym_for('owner'))
    or (target.role = 'member' and target.gym_id = app.gym_for('staff')), false) then
    raise exception 'you cannot reset this password' using errcode = 'insufficient_privilege';
  end if;
  update public.users set
    must_change_password = true,
    temp_password_expires_at = now() + interval '72 hours',
    auth_user_id = coalesce(auth_user_id, p_auth)
  where id = p_user returning auth_user_id into result;
  return result;
end $$;

-- The same protection as before. Sign-in details can now also change inside the app's own
-- "security definer" functions, such as the one above, which check the caller themselves.
create or replace function app.guard_user() returns trigger
language plpgsql set search_path = '' as $$
begin
  if not app.is_api() then
    return new;
  end if;
  if tg_op = 'INSERT' then
    if new.is_superadmin then
      raise exception 'is_superadmin cannot be set' using errcode = 'insufficient_privilege';
    end if;
    return new;
  end if;
  if new.is_superadmin is distinct from old.is_superadmin then
    raise exception 'is_superadmin cannot be changed' using errcode = 'insufficient_privilege';
  end if;
  if current_user = 'repdesk_api' and not app.is_superadmin() and (
       old.is_superadmin
    or new.email is distinct from old.email
    or new.phone is distinct from old.phone
    or new.auth_user_id is distinct from old.auth_user_id) then
    raise exception 'only the superadmin can change this' using errcode = 'insufficient_privilege';
  end if;
  return new;
end $$;

-- Support access now lasts 24 hours at most.
create or replace function app.guard_gym() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.slug is distinct from old.slug then
    raise exception 'a gym slug cannot be changed' using errcode = 'restrict_violation';
  end if;
  if app.is_api() and not app.is_superadmin() and (
       new.status is distinct from old.status
    or new.suspended_at is distinct from old.suspended_at
    or new.support_access_until is distinct from old.support_access_until) then
    raise exception 'only the superadmin can change this' using errcode = 'insufficient_privilege';
  end if;
  if new.support_access_until is distinct from old.support_access_until
     and new.support_access_until > now() + interval '24 hours' then
    raise exception 'support access can last 24 hours at most' using errcode = 'restrict_violation';
  end if;
  return new;
end $$;

revoke execute on function app.rate_hit(text, integer, integer), app.rate_undo(text, boolean),
  app.start_request(uuid, text, uuid), app.issue_temp_password(uuid, uuid) from public;
grant execute on function app.rate_hit(text, integer, integer), app.rate_undo(text, boolean),
  app.start_request(uuid, text, uuid), app.issue_temp_password(uuid, uuid) to repdesk_api;

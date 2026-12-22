-- gym_id is empty for platform-wide actions.
create table public.audit_log (
  id bigint generated always as identity primary key,
  gym_id uuid references public.gyms (id),
  actor_user_id uuid references public.users (id),
  action text not null check (btrim(action) <> ''),
  entity_type text not null,
  entity_id uuid,
  details jsonb,
  created_at timestamptz not null default now()
);
create index on public.audit_log (gym_id, created_at);
create index on public.audit_log (actor_user_id);

-- The actor is always the signed-in user, and the time is always now.
create function app.prepare_audit_entry() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.actor_user_id is not null and new.actor_user_id is distinct from app.user_id() then
    raise exception 'an audit entry can only name the signed-in user' using errcode = 'insufficient_privilege';
  end if;
  new.actor_user_id := app.user_id();
  new.created_at := now();
  return new;
end $$;
create trigger prepare before insert on public.audit_log for each row execute function app.prepare_audit_entry();
create trigger no_change before update or delete on public.audit_log for each row execute function app.forbid_change();
create trigger no_truncate before truncate on public.audit_log for each statement execute function app.forbid_change();
alter table public.audit_log enable row level security;

-- Opening or closing support access is always logged against the gym, where its owner can see it.
create function app.log_support_access() returns trigger
language plpgsql set search_path = '' as $$
begin
  insert into public.audit_log (gym_id, action, entity_type, entity_id, details)
  values (
    new.id,
    case when new.support_access_until > now() then 'support_access_opened' else 'support_access_closed' end,
    'gym', new.id, jsonb_build_object('until', new.support_access_until)
  );
  return null;
end $$;
create trigger log_support_access after update of support_access_until on public.gyms for each row
  when (new.support_access_until is distinct from old.support_access_until)
  execute function app.log_support_access();
create trigger log_support_access_new after insert on public.gyms for each row
  when (new.support_access_until is not null) execute function app.log_support_access();

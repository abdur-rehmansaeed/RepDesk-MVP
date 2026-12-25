-- "completed" only means the time has passed. conducted_at means the coach confirmed the session took place.
alter table public.sessions add column conducted_at timestamptz,
  add constraint sessions_conducted_not_cancelled check (conducted_at is null or status <> 'cancelled');

-- The only way to set it: the session's own coach, once the session has ended. The API role has no direct
-- update right on the column. Status is set too, so a marked session can no longer be moved.
create function app.mark_conducted(p_session uuid) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
begin
  update public.sessions set status = 'completed', conducted_at = now()
    where id = p_session and gym_id = app.gym_for('coach') and coach_id = app.coach_id()
      and status <> 'cancelled' and ends_at <= now() and conducted_at is null;
  return found;
end $$;

revoke execute on function app.mark_conducted(uuid) from public;
grant execute on function app.mark_conducted(uuid) to repdesk_api;

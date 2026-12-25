-- Task 11: audit log entries are kept for 24 hours. This file only makes the cleanup possible. It deletes nothing.

-- As before, entries cannot be edited and the table cannot be emptied. New: an entry older than 24 hours can be deleted,
-- but only by app.delete_old_audit_entries() below. The time of an entry always comes from the database (0010).
create function app.guard_audit_entry() returns trigger
language plpgsql set search_path = '' as $$
begin
  if tg_op = 'DELETE' and old.created_at < now() - interval '24 hours'
      and current_setting('app.audit_cleanup', true) = 'on' then
    return old;
  end if;
  raise exception 'audit_log: % is not allowed', lower(tg_op) using errcode = 'restrict_violation';
end $$;
drop trigger no_change on public.audit_log;
create trigger no_change before update or delete on public.audit_log for each row execute function app.guard_audit_entry();

-- Takes no options, so whoever runs it cannot choose what is deleted. Not granted to the API or the worker.
create function app.delete_old_audit_entries() returns bigint
language plpgsql volatile security definer set search_path = '' as $$
declare
  deleted bigint;
begin
  perform set_config('app.audit_cleanup', 'on', true);
  delete from public.audit_log where created_at < now() - interval '24 hours';
  get diagnostics deleted = row_count;
  perform set_config('app.audit_cleanup', '', true);
  return deleted;
end $$;
revoke execute on function app.delete_old_audit_entries() from public;

-- The cleanup looks for old entries in all gyms at once.
create index on public.audit_log (created_at);

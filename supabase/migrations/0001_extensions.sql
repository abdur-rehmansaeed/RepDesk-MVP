-- Extensions and the private "app" schema for helper functions.

create extension if not exists pgcrypto with schema extensions;
create extension if not exists btree_gist with schema extensions;
create extension if not exists vector with schema extensions;

create schema app;
revoke all on schema app from public;

-- The browser-facing Supabase roles get no access to anything created from here on.
alter default privileges for role postgres in schema public revoke all on tables from anon, authenticated;
alter default privileges for role postgres in schema public revoke all on sequences from anon, authenticated;
alter default privileges for role postgres in schema public revoke all on functions from anon, authenticated;

-- Shared trigger functions. The identity functions they call are created in 0011.

-- The real clock, not now(), so an edit always differs from created_at (import undo relies on it).
create function app.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := clock_timestamp();
  return new;
end $$;

create function app.forbid_change() returns trigger
language plpgsql set search_path = '' as $$
begin
  raise exception '%: % is not allowed', tg_table_name, lower(tg_op) using errcode = 'restrict_violation';
end $$;

-- Sets the column named in the trigger argument to the signed-in user.
create function app.stamp_user() returns trigger
language plpgsql set search_path = '' as $$
begin
  if app.is_api() then
    new := jsonb_populate_record(new, jsonb_build_object(tg_argv[0], app.user_id()));
  end if;
  return new;
end $$;

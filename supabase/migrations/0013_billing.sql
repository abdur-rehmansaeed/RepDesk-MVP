-- Stage 3: what each gym pays, and the restricted role the worker connects as.

-- Terms only the superadmin may see. Every gym gets a row when it is created.
create table public.gym_accounts (
  gym_id uuid primary key references public.gyms (id),
  monthly_fee integer not null default 5000 check (monthly_fee >= 0),
  due_day integer not null default 5 check (due_day between 1 and 28),
  ai_monthly_tokens bigint not null default 2000000 check (ai_monthly_tokens >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create trigger touch before update on public.gym_accounts for each row execute function app.touch_updated_at();
alter table public.gym_accounts enable row level security;

insert into public.gym_accounts (gym_id) select id from public.gyms;

create function app.add_gym_account() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.gym_accounts (gym_id) values (new.id);
  return null;
end $$;
revoke execute on function app.add_gym_account() from public;
create trigger add_account after insert on public.gyms for each row execute function app.add_gym_account();

grant select on public.gym_accounts to repdesk_api;
grant update (monthly_fee, due_day, ai_monthly_tokens) on public.gym_accounts to repdesk_api;
create policy superadmin on public.gym_accounts for all to repdesk_api
  using ((select app.is_superadmin())) with check ((select app.is_superadmin()));

-- A new gym starts with reminder rules and a signup poster.
create policy superadmin_add on public.reminder_rules for insert to repdesk_api
  with check ((select app.is_superadmin()));
create policy superadmin_add on public.signup_links for insert to repdesk_api
  with check ((select app.is_superadmin()));

-- ---------- The worker's role ----------
-- It serves every gym, so its rules are not per gym. It can only do what its jobs need.
-- No password here on purpose: the role cannot sign in until one is set.
create role repdesk_worker with login noinherit nocreatedb nocreaterole;
grant usage on schema public, app to repdesk_worker;

grant select on public.gyms, public.gym_settings, public.gym_accounts, public.saas_invoices to repdesk_worker;
grant insert (gym_id, period_month, amount, due_on) on public.saas_invoices to repdesk_worker;
create policy worker on public.gyms for select to repdesk_worker using (true);
create policy worker on public.gym_settings for select to repdesk_worker using (true);
create policy worker on public.gym_accounts for select to repdesk_worker using (true);
create policy worker on public.saas_invoices for select to repdesk_worker using (true);
create policy worker_add on public.saas_invoices for insert to repdesk_worker with check (received_at is null);

create table public.gyms (
  id uuid primary key default gen_random_uuid(),
  name text not null check (btrim(name) <> ''),
  slug text not null unique check (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' and length(slug) <= 50),
  status text not null default 'active' check (status in ('active', 'suspended')),
  suspended_at timestamptz,
  logo_path text,
  address text,
  phone text,
  opening_hours jsonb,
  support_access_until timestamptz check (isfinite(support_access_until)),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create function app.reserved_slugs() returns text[]
language sql immutable set search_path = '' as $$
  select array[
    'admin', 'dashboard', 'members', 'fees', 'schedule', 'messages', 'settings', 'coach', 'me',
    'book', 'chat', 'join', 'assistant',
    'login', 'logout', 'signin', 'signup', 'register', 'auth', 'account', 'password',
    'set-password', 'reset-password', 'forgot-password',
    'api', 'webhooks', 'health', 'static', 'public', 'assets', 'images', 'app', 'www', 'docs',
    'repdesk', 'support', 'help', 'about', 'contact', 'pricing', 'terms', 'privacy', 'status'
  ]
$$;

-- The slug always comes from the name; a taken or reserved one gets the next number.
create function app.set_gym_slug() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  base text := btrim(left(btrim(regexp_replace(lower(new.name), '[^a-z0-9]+', '-', 'g'), '-'), 50), '-');
  candidate text;
  n integer := 1;
begin
  if base = '' then
    base := 'gym';
  end if;
  candidate := base;
  perform pg_advisory_xact_lock(hashtext('app.set_gym_slug'));
  while candidate = any (app.reserved_slugs())
     or exists (select 1 from public.gyms where slug = candidate) loop
    n := n + 1;
    candidate := rtrim(left(base, 49 - length(n::text)), '-') || '-' || n;
  end loop;
  new.slug := candidate;
  return new;
end $$;

create function app.guard_gym() returns trigger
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
  return new;
end $$;

create trigger set_slug before insert on public.gyms for each row execute function app.set_gym_slug();
create trigger guard before update on public.gyms for each row execute function app.guard_gym();
create trigger touch before update on public.gyms for each row execute function app.touch_updated_at();
alter table public.gyms enable row level security;

create table public.branches (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  name text not null check (btrim(name) <> ''),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, name)
);
create trigger touch before update on public.branches for each row execute function app.touch_updated_at();
alter table public.branches enable row level security;

create table public.gym_settings (
  gym_id uuid primary key references public.gyms (id),
  grace_days integer not null default 3 check (grace_days >= 0),
  renewal_rule text not null default 'from_expiry_within_grace'
    check (renewal_rule in ('from_expiry_within_grace', 'from_payment_date')),
  booking_cutoff_minutes integer not null default 120 check (booking_cutoff_minutes >= 0),
  pt_fee_mode text not null default 'separate' check (pt_fee_mode in ('separate', 'included')),
  send_from time not null default '09:00',
  send_until time not null default '21:00',
  block_booking_when_overdue boolean not null default false,
  last_receipt_no integer not null default 0 check (last_receipt_no >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (send_until > send_from)
);
create trigger touch before update on public.gym_settings for each row execute function app.touch_updated_at();
alter table public.gym_settings enable row level security;

create table public.saas_invoices (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  period_month date not null check (extract(day from period_month) = 1),
  amount integer not null check (amount >= 0),
  due_on date not null,
  received_at timestamptz,
  received_by uuid,
  note text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, period_month)
);
create index on public.saas_invoices (received_by);
create trigger touch before update on public.saas_invoices for each row execute function app.touch_updated_at();
alter table public.saas_invoices enable row level security;

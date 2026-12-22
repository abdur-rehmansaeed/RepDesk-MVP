create table public.signup_links (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  branch_id uuid not null,
  code text not null unique,
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, branch_id) references public.branches (gym_id, id)
);
create index on public.signup_links (gym_id, branch_id);
create trigger touch before update on public.signup_links for each row execute function app.touch_updated_at();
alter table public.signup_links enable row level security;

create table public.signup_requests (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  branch_id uuid not null,
  link_id uuid not null,
  plan_id uuid not null,
  member_id uuid,
  full_name text not null check (btrim(full_name) <> ''),
  phone text not null check (phone ~ '^\+[1-9][0-9]{7,14}$'),
  starts_on date not null,
  quoted_fee integer not null check (quoted_fee >= 0),
  consent_at timestamptz not null,
  status text not null default 'pending' check (status in ('pending', 'approved', 'rejected', 'expired')),
  expires_at timestamptz not null,
  reviewed_by uuid references public.users (id),
  reviewed_at timestamptz,
  reject_reason text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, branch_id) references public.branches (gym_id, id),
  foreign key (gym_id, link_id) references public.signup_links (gym_id, id),
  foreign key (gym_id, plan_id) references public.plans (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id)
);
create index signup_requests_pending on public.signup_requests (gym_id, created_at) where status = 'pending';
create index on public.signup_requests (gym_id, branch_id);
create index on public.signup_requests (gym_id, link_id);
create index on public.signup_requests (gym_id, plan_id);
create index on public.signup_requests (gym_id, member_id);
create index on public.signup_requests (reviewed_by);
create trigger touch before update on public.signup_requests for each row execute function app.touch_updated_at();
alter table public.signup_requests enable row level security;

create table public.coach_availability (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  branch_id uuid not null,
  coach_id uuid not null,
  weekday integer not null check (weekday between 1 and 7), -- 1 is Monday
  start_time time not null,
  end_time time not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, branch_id) references public.branches (gym_id, id),
  foreign key (gym_id, coach_id) references public.coaches (gym_id, id),
  check (end_time > start_time)
);
create index on public.coach_availability (gym_id, branch_id);
create index on public.coach_availability (gym_id, coach_id);
create trigger touch before update on public.coach_availability for each row execute function app.touch_updated_at();
alter table public.coach_availability enable row level security;

create table public.coach_time_off (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  coach_id uuid not null,
  starts_at timestamptz not null,
  ends_at timestamptz not null,
  reason text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, coach_id) references public.coaches (gym_id, id),
  check (ends_at > starts_at)
);
create index on public.coach_time_off (gym_id, coach_id);
create trigger touch before update on public.coach_time_off for each row execute function app.touch_updated_at();
alter table public.coach_time_off enable row level security;

create table public.trainer_assignments (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  branch_id uuid not null,
  coach_id uuid not null,
  member_id uuid not null,
  start_time time not null,
  session_minutes integer not null check (session_minutes > 0),
  starts_on date not null,
  ends_on date,
  created_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, branch_id) references public.branches (gym_id, id),
  foreign key (gym_id, coach_id) references public.coaches (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id),
  check (ends_on >= starts_on)
);
create index on public.trainer_assignments (gym_id, branch_id);
create index on public.trainer_assignments (gym_id, coach_id);
create index on public.trainer_assignments (gym_id, member_id);
create index on public.trainer_assignments (created_by);
create trigger stamp before insert on public.trainer_assignments for each row execute function app.stamp_user('created_by');
create trigger touch before update on public.trainer_assignments for each row execute function app.touch_updated_at();
alter table public.trainer_assignments enable row level security;

create table public.booking_series (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  branch_id uuid not null,
  coach_id uuid not null,
  member_id uuid not null,
  weekdays integer[] not null check (cardinality(weekdays) > 0 and weekdays <@ array[1, 2, 3, 4, 5, 6, 7]),
  start_time time not null,
  session_minutes integer not null check (session_minutes > 0),
  starts_on date not null,
  ends_on date not null,
  fee_mode text not null check (fee_mode in ('separate', 'included')),
  status text not null default 'active' check (status in ('active', 'cancelled')),
  booked_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, branch_id) references public.branches (gym_id, id),
  foreign key (gym_id, coach_id) references public.coaches (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id),
  check (ends_on >= starts_on and ends_on <= starts_on + interval '1 month')
);
create index on public.booking_series (gym_id, branch_id);
create index on public.booking_series (gym_id, coach_id);
create index on public.booking_series (gym_id, member_id);
create index on public.booking_series (booked_by);
create trigger stamp before insert on public.booking_series for each row execute function app.stamp_user('booked_by');
create trigger touch before update on public.booking_series for each row execute function app.touch_updated_at();
alter table public.booking_series enable row level security;

alter table public.charges add column booking_series_id uuid,
  add foreign key (gym_id, booking_series_id) references public.booking_series (gym_id, id);
create index on public.charges (gym_id, booking_series_id);

create table public.sessions (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  branch_id uuid not null,
  coach_id uuid not null,
  member_id uuid not null,
  series_id uuid,
  assignment_id uuid,
  starts_at timestamptz not null,
  ends_at timestamptz not null,
  status text not null default 'booked' check (status in ('booked', 'completed', 'cancelled')),
  cancelled_at timestamptz,
  cancelled_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, branch_id) references public.branches (gym_id, id),
  foreign key (gym_id, coach_id) references public.coaches (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id),
  foreign key (gym_id, series_id) references public.booking_series (gym_id, id),
  foreign key (gym_id, assignment_id) references public.trainer_assignments (gym_id, id),
  check (ends_at > starts_at),
  constraint sessions_coach_no_overlap exclude using gist (
    gym_id with =, coach_id with =, tstzrange(starts_at, ends_at) with &&
  ) where (status <> 'cancelled'),
  constraint sessions_member_no_overlap exclude using gist (
    gym_id with =, member_id with =, tstzrange(starts_at, ends_at) with &&
  ) where (status <> 'cancelled')
);
create index on public.sessions (gym_id, starts_at);
create index on public.sessions (gym_id, branch_id);
create index on public.sessions (gym_id, coach_id);
create index on public.sessions (gym_id, member_id);
create index on public.sessions (gym_id, series_id);
create index on public.sessions (gym_id, assignment_id);
create index on public.sessions (cancelled_by);
create trigger touch before update on public.sessions for each row execute function app.touch_updated_at();
alter table public.sessions enable row level security;

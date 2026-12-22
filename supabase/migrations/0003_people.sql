create table public.users (
  id uuid primary key default gen_random_uuid(),
  auth_user_id uuid unique references auth.users (id) on delete set null,
  full_name text not null check (btrim(full_name) <> ''),
  email text unique check (email = lower(email)),
  phone text unique check (phone ~ '^\+[1-9][0-9]{7,14}$'),
  is_superadmin boolean not null default false,
  must_change_password boolean not null default false,
  temp_password_expires_at timestamptz,
  last_sign_in_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (email is not null or phone is not null)
);

-- Nobody can grant or remove superadmin through the API.
create function app.guard_user() returns trigger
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
  if not app.is_superadmin() and (
       old.is_superadmin
    or new.email is distinct from old.email
    or new.phone is distinct from old.phone
    or new.auth_user_id is distinct from old.auth_user_id) then
    raise exception 'only the superadmin can change this' using errcode = 'insufficient_privilege';
  end if;
  return new;
end $$;
create trigger guard before insert or update on public.users for each row execute function app.guard_user();
create trigger touch before update on public.users for each row execute function app.touch_updated_at();
alter table public.users enable row level security;

alter table public.saas_invoices add foreign key (received_by) references public.users (id);

create table public.gym_users (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  user_id uuid not null references public.users (id),
  role text not null check (role in ('owner', 'staff', 'coach', 'member')),
  is_active boolean not null default true,
  created_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, user_id)
);
create unique index gym_users_one_active_owner on public.gym_users (gym_id) where role = 'owner' and is_active;
create index on public.gym_users (user_id);
create index on public.gym_users (created_by);
create trigger stamp before insert on public.gym_users for each row execute function app.stamp_user('created_by');
create trigger touch before update on public.gym_users for each row execute function app.touch_updated_at();
alter table public.gym_users enable row level security;

create table public.members (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  branch_id uuid not null,
  user_id uuid,
  full_name text not null check (btrim(full_name) <> ''),
  phone text not null check (phone ~ '^\+[1-9][0-9]{7,14}$'),
  joined_on date not null,
  whatsapp_consent_at timestamptz,
  whatsapp_opted_out_at timestamptz,
  archived_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, user_id),
  foreign key (gym_id, branch_id) references public.branches (gym_id, id),
  foreign key (gym_id, user_id) references public.gym_users (gym_id, user_id)
);
create index on public.members (gym_id, branch_id);
create index on public.members (gym_id, phone);
create index on public.members (gym_id, lower(full_name));
create trigger touch before update on public.members for each row execute function app.touch_updated_at();
alter table public.members enable row level security;

-- user_id can be any gym user, so an owner or staff member can also have a coach profile.
create table public.coaches (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  branch_id uuid not null,
  user_id uuid,
  display_name text not null check (btrim(display_name) <> ''),
  coach_type text not null check (coach_type in ('general', 'personal', 'both')),
  monthly_pt_fee integer not null default 0 check (monthly_pt_fee >= 0),
  session_minutes integer not null default 60 check (session_minutes > 0),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, user_id),
  foreign key (gym_id, branch_id) references public.branches (gym_id, id),
  foreign key (gym_id, user_id) references public.gym_users (gym_id, user_id)
);
create index on public.coaches (gym_id, branch_id);
create trigger touch before update on public.coaches for each row execute function app.touch_updated_at();
alter table public.coaches enable row level security;

create table public.password_setup_links (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  member_id uuid not null,
  token_hash bytea not null unique,
  purpose text not null check (purpose in ('setup', 'reset')),
  expires_at timestamptz not null,
  used_at timestamptz,
  created_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id)
);
create index on public.password_setup_links (gym_id, member_id);
create index on public.password_setup_links (created_by);
create trigger stamp before insert on public.password_setup_links for each row execute function app.stamp_user('created_by');
create trigger touch before update on public.password_setup_links for each row execute function app.touch_updated_at();
alter table public.password_setup_links enable row level security;

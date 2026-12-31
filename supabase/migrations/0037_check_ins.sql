-- Task 20, part B: members checked in at the desk. This file only adds a table. It changes and deletes no data.

create table public.check_ins (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  branch_id uuid not null,
  member_id uuid not null,
  checked_in_at timestamptz not null default now(),
  checked_in_by uuid references public.users (id),
  exercise_type text check (exercise_type in ('strength', 'cardio', 'class', 'personal_training')),
  -- Set when no membership was running and someone pressed "Check in anyway". That person is checked_in_by.
  despite text check (despite in ('expired', 'frozen', 'upcoming', 'none')),
  undone_at timestamptz,
  undone_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, branch_id) references public.branches (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id),
  check (undone_at is not null or undone_by is null)
);
create index on public.check_ins (gym_id, checked_in_at);
create index on public.check_ins (gym_id, member_id, checked_in_at);
create index on public.check_ins (gym_id, branch_id);
create index on public.check_ins (checked_in_by);
create index on public.check_ins (undone_by);

-- A check-in is changed on its own day only, and stays on record when it is undone.
create function app.guard_check_in() returns trigger
language plpgsql set search_path = '' as $$
begin
  if tg_op = 'INSERT' then
    new.undone_at := null;
    new.undone_by := null;
    return new;
  end if;
  if old.undone_at is not null then
    raise exception 'this check-in was already undone' using errcode = 'restrict_violation';
  end if;
  if app.local_day(old.checked_in_at) <> app.today() then
    raise exception 'a check-in can only be changed on the same day' using errcode = 'restrict_violation';
  end if;
  if new.undone_at is not null then
    new.undone_at := now();
    new.undone_by := app.user_id();
    new.exercise_type := old.exercise_type;
  end if;
  return new;
end $$;
revoke execute on function app.guard_check_in() from public;

create trigger guard before insert or update on public.check_ins for each row execute function app.guard_check_in();
create trigger stamp before insert on public.check_ins for each row execute function app.stamp_user('checked_in_by');
create trigger touch before update on public.check_ins for each row execute function app.touch_updated_at();
create trigger no_delete before delete on public.check_ins for each row execute function app.forbid_change();
create trigger no_truncate before truncate on public.check_ins for each statement execute function app.forbid_change();

alter table public.check_ins enable row level security;
grant select, insert on public.check_ins to repdesk_api;
grant update (exercise_type, undone_at) on public.check_ins to repdesk_api;

-- Only the owner and desk staff of the gym. Not coaches, members or the superadmin.
create policy desk_read on public.check_ins for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')));
create policy desk_add on public.check_ins for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner', 'staff')));
create policy desk_edit on public.check_ins for update to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')))
  with check (gym_id = (select app.gym_for('owner', 'staff')));

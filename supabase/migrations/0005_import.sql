create table public.import_batches (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  file_name text not null,
  storage_path text,
  mapping jsonb not null default '{}',
  status text not null default 'uploaded'
    check (status in ('uploaded', 'previewed', 'imported', 'confirmed', 'undone')),
  created_by uuid references public.users (id),
  confirmed_by uuid references public.users (id),
  confirmed_at timestamptz,
  undone_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id)
);
create index on public.import_batches (created_by);
create index on public.import_batches (confirmed_by);
create trigger stamp before insert on public.import_batches for each row execute function app.stamp_user('created_by');
create trigger touch before update on public.import_batches for each row execute function app.touch_updated_at();
alter table public.import_batches enable row level security;

create table public.import_rows (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  batch_id uuid not null,
  row_number integer not null check (row_number > 0),
  raw jsonb not null,
  status text not null check (status in ('valid', 'error', 'duplicate', 'skipped', 'imported')),
  errors jsonb,
  member_id uuid,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, batch_id, row_number),
  foreign key (gym_id, batch_id) references public.import_batches (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id)
);
create index on public.import_rows (gym_id, member_id);
create trigger touch before update on public.import_rows for each row execute function app.touch_updated_at();
alter table public.import_rows enable row level security;

-- Which import created a record.
alter table public.members add column import_batch_id uuid,
  add foreign key (gym_id, import_batch_id) references public.import_batches (gym_id, id);
create index on public.members (gym_id, import_batch_id);
alter table public.memberships add column import_batch_id uuid,
  add foreign key (gym_id, import_batch_id) references public.import_batches (gym_id, id);
create index on public.memberships (gym_id, import_batch_id);
alter table public.charges add column import_batch_id uuid,
  add foreign key (gym_id, import_batch_id) references public.import_batches (gym_id, id);
create index on public.charges (gym_id, import_batch_id);
alter table public.payments add column import_batch_id uuid,
  add foreign key (gym_id, import_batch_id) references public.import_batches (gym_id, id);
create index on public.payments (gym_id, import_batch_id);

-- Imported past payments have no known receiver; every other payment does.
alter table public.payments add check (received_by is not null or import_batch_id is not null);
create trigger stamp before insert on public.payments for each row
  when (new.import_batch_id is null) execute function app.stamp_user('received_by');

-- Undoes an import: voids its payments and charges, cancels its memberships, archives its members.
-- An import must insert its records and not update them, so created_at = updated_at means "not edited".
create function app.undo_import(p_gym uuid, p_batch uuid) returns void
language plpgsql set search_path = '' as $$
declare
  reason constant text := 'Import undone';
begin
  perform 1 from public.import_batches
    where gym_id = p_gym and id = p_batch and status in ('imported', 'confirmed') for update;
  if not found then
    raise exception 'this import cannot be undone' using errcode = 'restrict_violation';
  end if;
  perform 1 from public.members where gym_id = p_gym and import_batch_id = p_batch for update;
  perform 1 from public.memberships where gym_id = p_gym and import_batch_id = p_batch for update;
  perform 1 from public.payments where gym_id = p_gym and import_batch_id = p_batch for update;
  perform 1 from public.charges where gym_id = p_gym and import_batch_id = p_batch for update;

  if exists (select 1 from public.members where gym_id = p_gym and import_batch_id = p_batch and updated_at <> created_at)
  or exists (select 1 from public.memberships where gym_id = p_gym and import_batch_id = p_batch and updated_at <> created_at)
  or exists (select 1 from public.payments where gym_id = p_gym and import_batch_id = p_batch and updated_at <> created_at)
  or exists (select 1 from public.charges where gym_id = p_gym and import_batch_id = p_batch and updated_at <> created_at) then
    raise exception 'imported records were edited after the import' using errcode = 'restrict_violation';
  end if;

  if exists (
    select 1 from public.payment_allocations a
    join public.charges c on c.gym_id = a.gym_id and c.id = a.charge_id
    join public.payments p on p.gym_id = a.gym_id and p.id = a.payment_id
    where a.gym_id = p_gym and (c.import_batch_id = p_batch or p.import_batch_id = p_batch)
      and c.import_batch_id is distinct from p.import_batch_id)
  or exists (
    select 1 from public.members m
    where m.gym_id = p_gym and m.import_batch_id = p_batch and (
      exists (select 1 from public.payments x where x.gym_id = p_gym and x.member_id = m.id and x.import_batch_id is distinct from p_batch)
      or exists (select 1 from public.charges x where x.gym_id = p_gym and x.member_id = m.id and x.import_batch_id is distinct from p_batch)
      or exists (select 1 from public.memberships x where x.gym_id = p_gym and x.member_id = m.id and x.import_batch_id is distinct from p_batch))) then
    raise exception 'imported members have newer payments, charges or memberships' using errcode = 'restrict_violation';
  end if;

  -- Payments first: a charge with a valid payment cannot be voided.
  update public.payments set voided_at = now(), void_reason = reason where gym_id = p_gym and import_batch_id = p_batch;
  update public.charges set voided_at = now(), void_reason = reason where gym_id = p_gym and import_batch_id = p_batch;
  update public.memberships set cancelled_at = now(), cancel_reason = reason where gym_id = p_gym and import_batch_id = p_batch;
  update public.members set archived_at = now() where gym_id = p_gym and import_batch_id = p_batch;
  update public.import_batches set status = 'undone', undone_at = now() where gym_id = p_gym and id = p_batch;
end $$;

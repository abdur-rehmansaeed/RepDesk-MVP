-- Money is whole rupees.

create table public.plans (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  name text not null check (btrim(name) <> ''),
  duration_value integer not null check (duration_value > 0),
  duration_unit text not null check (duration_unit in ('day', 'month')),
  fee integer not null check (fee >= 0),
  admission_fee integer not null default 0 check (admission_fee >= 0),
  includes_pt boolean not null default false,
  archived_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id)
);
create unique index plans_active_name on public.plans (gym_id, name) where archived_at is null;
create trigger touch before update on public.plans for each row execute function app.touch_updated_at();
alter table public.plans enable row level security;

create table public.memberships (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  member_id uuid not null,
  plan_id uuid not null,
  starts_on date not null,
  expires_on date not null,
  agreed_fee integer not null check (agreed_fee >= 0),
  cancelled_at timestamptz,
  cancelled_by uuid references public.users (id),
  cancel_reason text check (btrim(cancel_reason) <> ''),
  created_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id),
  foreign key (gym_id, plan_id) references public.plans (gym_id, id),
  check (expires_on >= starts_on),
  check ((cancelled_at is null) = (cancel_reason is null)),
  -- Deferrable so a freeze can move this membership and a later renewal in one transaction.
  constraint memberships_no_overlap exclude using gist (
    gym_id with =, member_id with =, daterange(starts_on, expires_on, '[]') with &&
  ) where (cancelled_at is null) deferrable initially immediate
);
create index on public.memberships (gym_id, member_id);
create index on public.memberships (gym_id, plan_id);
create index on public.memberships (gym_id, expires_on);
create index on public.memberships (created_by);
create index on public.memberships (cancelled_by);

create function app.guard_membership() returns trigger
language plpgsql set search_path = '' as $$
begin
  if app.is_api() and new.cancelled_at is not null and old.cancelled_at is null then
    new.cancelled_at := now();
    new.cancelled_by := app.user_id();
  end if;
  return new;
end $$;
create trigger guard before update on public.memberships for each row execute function app.guard_membership();
create trigger stamp before insert on public.memberships for each row execute function app.stamp_user('created_by');
create trigger touch before update on public.memberships for each row execute function app.touch_updated_at();
alter table public.memberships enable row level security;

create table public.freezes (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  membership_id uuid not null,
  starts_on date not null,
  ends_on date not null,
  reason text,
  created_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, membership_id) references public.memberships (gym_id, id),
  check (ends_on >= starts_on),
  constraint freezes_no_overlap exclude using gist (
    gym_id with =, membership_id with =, daterange(starts_on, ends_on, '[]') with &&
  )
);
create index on public.freezes (gym_id, membership_id);
create index on public.freezes (created_by);
create trigger stamp before insert on public.freezes for each row execute function app.stamp_user('created_by');
create trigger touch before update on public.freezes for each row execute function app.touch_updated_at();
alter table public.freezes enable row level security;

create table public.charges (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  member_id uuid not null,
  membership_id uuid,
  kind text not null check (kind in ('membership', 'admission', 'personal_training', 'opening_balance')),
  description text,
  amount integer not null check (amount >= 0),
  discount_amount integer not null default 0 check (discount_amount >= 0),
  discount_reason text check (btrim(discount_reason) <> ''),
  discounted_by uuid references public.users (id),
  due_on date not null,
  voided_at timestamptz,
  voided_by uuid references public.users (id),
  void_reason text check (btrim(void_reason) <> ''),
  created_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id),
  foreign key (gym_id, membership_id) references public.memberships (gym_id, id),
  check (discount_amount <= amount),
  check (discount_amount = 0 or discount_reason is not null),
  check ((voided_at is null) = (void_reason is null))
);
create index on public.charges (gym_id, member_id);
create index on public.charges (gym_id, membership_id);
create index on public.charges (gym_id, due_on);
create index on public.charges (discounted_by);
create index on public.charges (voided_by);
create index on public.charges (created_by);

create table public.payments (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  branch_id uuid not null,
  member_id uuid not null,
  receipt_no integer not null,
  amount integer not null check (amount > 0),
  received_at timestamptz not null default now(),
  received_by uuid references public.users (id),
  idempotency_key uuid not null,
  voided_at timestamptz,
  voided_by uuid references public.users (id),
  void_reason text check (btrim(void_reason) <> ''),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, receipt_no),
  unique (gym_id, idempotency_key),
  foreign key (gym_id, branch_id) references public.branches (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id),
  check ((voided_at is null) = (void_reason is null))
);
create index on public.payments (gym_id, branch_id);
create index on public.payments (gym_id, member_id);
create index on public.payments (gym_id, received_at);
create index on public.payments (received_by);
create index on public.payments (voided_by);

create table public.payment_allocations (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  payment_id uuid not null,
  charge_id uuid not null,
  amount integer not null check (amount > 0),
  created_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, payment_id, charge_id),
  foreign key (gym_id, payment_id) references public.payments (gym_id, id),
  foreign key (gym_id, charge_id) references public.charges (gym_id, id)
);
create index on public.payment_allocations (gym_id, charge_id);

-- What valid (not voided) payments have paid towards a charge.
create function app.charge_paid(p_gym uuid, p_charge uuid) returns bigint
language sql volatile security definer set search_path = '' as $$
  select coalesce(sum(a.amount), 0)
  from public.payment_allocations a
  join public.payments p on p.gym_id = a.gym_id and p.id = a.payment_id
  where a.gym_id = p_gym and a.charge_id = p_charge and p.voided_at is null
$$;

create function app.guard_charge() returns trigger
language plpgsql set search_path = '' as $$
declare
  paid bigint;
begin
  if tg_op = 'INSERT' then
    if new.voided_at is not null then
      raise exception 'a new charge cannot be voided' using errcode = 'restrict_violation';
    end if;
    if app.is_api() then
      new.discounted_by := null;
      if new.discount_amount > 0 then
        if app.gym_role() is distinct from 'owner' then
          raise exception 'only the owner can give a discount' using errcode = 'insufficient_privilege';
        end if;
        new.discounted_by := app.user_id();
      end if;
    end if;
    return new;
  end if;

  if (new.id, new.gym_id, new.member_id, new.amount)
     is distinct from (old.id, old.gym_id, old.member_id, old.amount) then
    raise exception 'a charge amount and member cannot be changed' using errcode = 'restrict_violation';
  end if;
  if old.voided_at is not null then
    raise exception 'a voided charge cannot be changed' using errcode = 'restrict_violation';
  end if;

  paid := app.charge_paid(old.gym_id, old.id);

  if (new.discount_amount, new.discount_reason) is distinct from (old.discount_amount, old.discount_reason) then
    if app.is_api() then
      if app.gym_role() is distinct from 'owner' then
        raise exception 'only the owner can give a discount' using errcode = 'insufficient_privilege';
      end if;
      new.discounted_by := app.user_id();
    end if;
    if new.amount - new.discount_amount < paid then
      raise exception 'a discount cannot go below what is already paid' using errcode = 'restrict_violation';
    end if;
  end if;

  if new.voided_at is not null then
    if app.is_api() then
      if app.gym_role() is distinct from 'owner' and app.support_gym() is distinct from new.gym_id then
        raise exception 'only the owner can void a charge' using errcode = 'insufficient_privilege';
      end if;
      new.voided_at := now();
      new.voided_by := app.user_id();
    end if;
    if paid > 0 then
      raise exception 'a charge with a valid payment cannot be voided' using errcode = 'restrict_violation';
    end if;
  end if;
  return new;
end $$;

-- Gives each payment the gym's next receipt number.
create function app.prepare_payment() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if app.is_api() and new.gym_id is distinct from app.gym_id() then
    raise exception 'wrong gym' using errcode = 'insufficient_privilege';
  end if;
  if new.voided_at is not null then
    raise exception 'a new payment cannot be voided' using errcode = 'restrict_violation';
  end if;
  update public.gym_settings set last_receipt_no = last_receipt_no + 1
    where gym_id = new.gym_id returning last_receipt_no into new.receipt_no;
  if not found then
    raise exception 'gym settings are missing' using errcode = 'restrict_violation';
  end if;
  return new;
end $$;

-- The only change a payment allows is being voided once.
create function app.guard_payment() returns trigger
language plpgsql set search_path = '' as $$
declare
  can_change text[] := array['voided_at', 'voided_by', 'void_reason', 'updated_at'];
begin
  if old.voided_at is not null or new.voided_at is null
     or to_jsonb(new) - can_change is distinct from to_jsonb(old) - can_change then
    raise exception 'a payment can only be voided, once' using errcode = 'restrict_violation';
  end if;
  if app.is_api() then
    if app.gym_role() is distinct from 'owner' and app.support_gym() is distinct from new.gym_id then
      raise exception 'only the owner can void a payment' using errcode = 'insufficient_privilege';
    end if;
    new.voided_at := now();
    new.voided_by := app.user_id();
  end if;
  return new;
end $$;

-- Locks the payment and charge first, so two allocations at once cannot both fit.
create function app.check_allocation() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  pay public.payments;
  chg public.charges;
  used bigint;
begin
  if app.is_api() and new.gym_id is distinct from app.gym_id() then
    raise exception 'wrong gym' using errcode = 'insufficient_privilege';
  end if;
  select * into pay from public.payments where gym_id = new.gym_id and id = new.payment_id for update;
  select * into chg from public.charges where gym_id = new.gym_id and id = new.charge_id for update;
  if pay.id is null or chg.id is null then
    raise exception 'payment or charge not found' using errcode = 'foreign_key_violation';
  end if;
  if pay.member_id <> chg.member_id then
    raise exception 'the payment and charge belong to different members' using errcode = 'restrict_violation';
  end if;
  if pay.voided_at is not null or chg.voided_at is not null then
    raise exception 'the payment or charge is voided' using errcode = 'restrict_violation';
  end if;
  select coalesce(sum(amount), 0) into used
    from public.payment_allocations where gym_id = new.gym_id and payment_id = new.payment_id;
  if used + new.amount > pay.amount then
    raise exception 'allocations exceed the payment' using errcode = 'restrict_violation';
  end if;
  if app.charge_paid(new.gym_id, new.charge_id) + new.amount > chg.amount - chg.discount_amount then
    raise exception 'allocations exceed the charge' using errcode = 'restrict_violation';
  end if;
  return new;
end $$;

create trigger guard before insert or update on public.charges for each row execute function app.guard_charge();
create trigger stamp before insert on public.charges for each row execute function app.stamp_user('created_by');
create trigger touch before update on public.charges for each row execute function app.touch_updated_at();
create trigger no_delete before delete on public.charges for each row execute function app.forbid_change();
create trigger no_truncate before truncate on public.charges for each statement execute function app.forbid_change();
alter table public.charges enable row level security;

create trigger prepare before insert on public.payments for each row execute function app.prepare_payment();
create trigger guard before update on public.payments for each row execute function app.guard_payment();
create trigger touch before update on public.payments for each row execute function app.touch_updated_at();
create trigger no_delete before delete on public.payments for each row execute function app.forbid_change();
create trigger no_truncate before truncate on public.payments for each statement execute function app.forbid_change();
alter table public.payments enable row level security;

create trigger check_amounts before insert on public.payment_allocations for each row execute function app.check_allocation();
create trigger no_change before update or delete on public.payment_allocations for each row execute function app.forbid_change();
create trigger no_truncate before truncate on public.payment_allocations for each statement execute function app.forbid_change();
alter table public.payment_allocations enable row level security;

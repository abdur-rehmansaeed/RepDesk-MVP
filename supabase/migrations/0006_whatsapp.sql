create table public.meta_apps (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null unique references public.gyms (id),
  meta_app_id text not null,
  app_secret_encrypted bytea not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id)
);
create trigger touch before update on public.meta_apps for each row execute function app.touch_updated_at();
alter table public.meta_apps enable row level security;

create table public.whatsapp_accounts (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  meta_app_id uuid not null,
  waba_id text not null,
  phone_number_id text not null,
  access_token_encrypted bytea not null,
  verify_token text not null,
  status text not null check (status in ('connected', 'disconnected', 'error')),
  display_name text,
  display_phone text,
  quality_rating text,
  messaging_limit text,
  last_verified_at timestamptz,
  token_expires_at timestamptz,
  first_webhook_at timestamptz,
  disconnected_at timestamptz,
  disconnected_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, meta_app_id) references public.meta_apps (gym_id, id),
  check ((status = 'disconnected') = (disconnected_at is not null))
);
create unique index whatsapp_number_live_once on public.whatsapp_accounts (phone_number_id) where disconnected_at is null;
create index on public.whatsapp_accounts (gym_id, meta_app_id);
create index on public.whatsapp_accounts (disconnected_by);
create trigger touch before update on public.whatsapp_accounts for each row execute function app.touch_updated_at();
alter table public.whatsapp_accounts enable row level security;

create table public.message_templates (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  purpose text not null check (purpose in
    ('welcome', 'password_reset', 'before_expiry', 'on_expiry', 'overdue', 'partial_dues', 'receipt')),
  language text not null check (language in ('en', 'ur_latn')),
  name text not null,
  body text not null,
  meta_template_id text,
  status text not null default 'draft' check (status in ('draft', 'pending', 'approved', 'rejected')),
  rejection_reason text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, purpose, language)
);
create trigger touch before update on public.message_templates for each row execute function app.touch_updated_at();
alter table public.message_templates enable row level security;

create table public.reminder_rules (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  trigger text not null check (trigger in ('expiry', 'overdue', 'partial_dues')),
  offset_days integer not null,
  send_time time not null,
  language text not null check (language in ('en', 'ur_latn')),
  is_on boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, trigger, offset_days)
);
create trigger touch before update on public.reminder_rules for each row execute function app.touch_updated_at();
alter table public.reminder_rules enable row level security;

create table public.outbox (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  member_id uuid,
  template_id uuid,
  to_phone text not null check (to_phone ~ '^\+[1-9][0-9]{7,14}$'),
  purpose text not null,
  params jsonb not null default '{}',
  dedupe_key text not null,
  status text not null default 'queued'
    check (status in ('queued', 'held', 'sending', 'sent', 'delivered', 'read', 'failed', 'cancelled')),
  send_after timestamptz not null default now(),
  attempts integer not null default 0 check (attempts >= 0),
  last_error text,
  is_free_reply boolean,
  wa_message_id text,
  sent_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, dedupe_key),
  foreign key (gym_id, member_id) references public.members (gym_id, id),
  foreign key (gym_id, template_id) references public.message_templates (gym_id, id)
);
create index outbox_waiting on public.outbox (send_after) where status = 'queued';
create index on public.outbox (gym_id, member_id);
create index on public.outbox (gym_id, template_id);
create index on public.outbox (wa_message_id);
create trigger touch before update on public.outbox for each row execute function app.touch_updated_at();
alter table public.outbox enable row level security;

create table public.inbound_messages (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  account_id uuid not null,
  member_id uuid,
  from_phone text not null,
  wa_message_id text not null unique,
  body text,
  received_at timestamptz not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, account_id) references public.whatsapp_accounts (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id)
);
create index on public.inbound_messages (gym_id, from_phone, received_at);
create index on public.inbound_messages (gym_id, account_id);
create index on public.inbound_messages (gym_id, member_id);
create trigger touch before update on public.inbound_messages for each row execute function app.touch_updated_at();
alter table public.inbound_messages enable row level security;

create table public.message_events (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  outbox_id uuid not null,
  status text not null check (status in ('sent', 'delivered', 'read', 'failed')),
  occurred_at timestamptz not null,
  payload jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, outbox_id, status),
  foreign key (gym_id, outbox_id) references public.outbox (gym_id, id)
);
create trigger touch before update on public.message_events for each row execute function app.touch_updated_at();
alter table public.message_events enable row level security;

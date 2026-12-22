-- The embedding column is added when the AI model is chosen, because its size depends on the model.

create table public.documents (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  title text not null check (btrim(title) <> ''),
  storage_path text,
  body text,
  status text not null default 'uploaded' check (status in ('uploaded', 'processing', 'ready', 'failed')),
  uploaded_by uuid references public.users (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id)
);
create index on public.documents (uploaded_by);
create trigger stamp before insert on public.documents for each row execute function app.stamp_user('uploaded_by');
create trigger touch before update on public.documents for each row execute function app.touch_updated_at();
alter table public.documents enable row level security;

create table public.chunks (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  document_id uuid not null,
  position integer not null check (position >= 0),
  content text not null,
  model_name text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  unique (gym_id, document_id, position),
  foreign key (gym_id, document_id) references public.documents (gym_id, id) on delete cascade
);
create trigger touch before update on public.chunks for each row execute function app.touch_updated_at();
alter table public.chunks enable row level security;

create table public.chat_threads (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  user_id uuid not null,
  title text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, user_id) references public.gym_users (gym_id, user_id)
);
create index on public.chat_threads (gym_id, user_id);
create trigger touch before update on public.chat_threads for each row execute function app.touch_updated_at();
alter table public.chat_threads enable row level security;

create table public.chat_messages (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  thread_id uuid not null,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  input_tokens integer,
  output_tokens integer,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, thread_id) references public.chat_threads (gym_id, id)
);
create index on public.chat_messages (gym_id, thread_id, created_at);
create trigger touch before update on public.chat_messages for each row execute function app.touch_updated_at();
alter table public.chat_messages enable row level security;

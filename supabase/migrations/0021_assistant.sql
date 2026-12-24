-- Stage 13: search by meaning, document processing by the worker, and the monthly limit.

-- 768 numbers, as gemini-embedding-2 is asked to return. Another model means processing every document again.
-- Empty only for pieces made before this migration. Search skips those.
alter table public.chunks add column embedding extensions.vector(768);
create index chunks_embedding_idx on public.chunks using hnsw (embedding extensions.vector_cosine_ops);
grant insert (embedding), update (embedding) on public.chunks to repdesk_api;

alter table public.documents add column last_error text;
grant update (last_error) on public.documents to repdesk_api;

-- What this gym used this month, and its limit. The person cannot read other people's chats, only this total.
create function app.ai_usage(out used bigint, out allowed bigint)
language sql stable security definer set search_path = '' as $$
  select
    (select coalesce(sum(coalesce(m.input_tokens, 0) + coalesce(m.output_tokens, 0)), 0)::bigint
     from public.chat_messages m where m.gym_id = app.gym_for('owner', 'member')
       and m.created_at >= date_trunc('month', app.today())::timestamp at time zone 'Asia/Karachi'),
    (select a.ai_monthly_tokens from public.gym_accounts a where a.gym_id = app.gym_for('owner', 'member'))
$$;
revoke execute on function app.ai_usage() from public;
grant execute on function app.ai_usage() to repdesk_api;

-- The worker splits and embeds documents.
grant select on public.documents, public.chunks to repdesk_worker;
grant update (status, last_error) on public.documents to repdesk_worker;
grant insert, delete on public.chunks to repdesk_worker;
create policy worker on public.documents for select to repdesk_worker using (true);
create policy worker_edit on public.documents for update to repdesk_worker using (true) with check (true);
create policy worker on public.chunks for all to repdesk_worker using (true) with check (true);

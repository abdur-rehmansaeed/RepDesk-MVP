-- Stage 4: private file storage, and a gym's logo for its public poster and pages.
-- Only the API reaches this bucket, with the secret key. Files are stored under <gym id>/.
insert into storage.buckets (id, name, public, file_size_limit)
values ('gym-files', 'gym-files', false, 10485760)
on conflict (id) do nothing;

create function app.public_logo(p_slug text) returns text
language sql stable security definer set search_path = '' as $$
  select logo_path from public.gyms where slug = p_slug and status = 'active'
$$;
revoke execute on function app.public_logo(text) from public;
grant execute on function app.public_logo(text) to repdesk_api;

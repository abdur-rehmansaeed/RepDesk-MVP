-- Task 19: a phone number to call an owner, staff member or coach on. No existing record is changed.

-- Not a login: users.phone stays that. It is not unique, because the same person can also be a member, who signs in
-- with this number. Row-level security already lets people edit only their own row.
alter table public.users add column contact_phone text check (contact_phone ~ '^\+[1-9][0-9]{7,14}$');
grant update (contact_phone) on public.users to repdesk_api;

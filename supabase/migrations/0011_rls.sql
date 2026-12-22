-- Who is asking, what they may see, and the restricted role the API connects as.
-- The API sets app.user_id and app.gym_id in each transaction; the role is looked up here.

-- No password here on purpose: the role cannot sign in until one is set by hand.
create role repdesk_api with login noinherit nocreatedb nocreaterole;

-- ---------- Identity ----------

create function app.is_api() returns boolean
language sql stable set search_path = '' as $$
  select session_user = 'repdesk_api' or coalesce(current_setting('role', true), '') = 'repdesk_api'
$$;

create function app.user_id() returns uuid
language sql stable set search_path = '' as $$
  select nullif(current_setting('app.user_id', true), '')::uuid
$$;

create function app.gym_id() returns uuid
language sql stable set search_path = '' as $$
  select nullif(current_setting('app.gym_id', true), '')::uuid
$$;

create function app.is_superadmin() returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.users where id = app.user_id() and is_superadmin)
$$;

-- The user's role in the current gym; empty if they have none or the gym is suspended.
create function app.gym_role() returns text
language sql stable security definer set search_path = '' as $$
  select gu.role
  from public.gym_users gu
  join public.gyms g on g.id = gu.gym_id
  where gu.gym_id = app.gym_id() and gu.user_id = app.user_id() and gu.is_active and g.status = 'active'
$$;

-- The current gym if the user holds one of these roles in it, otherwise empty.
create function app.gym_for(variadic roles text[]) returns uuid
language sql stable set search_path = '' as $$
  select case when app.gym_role() = any (roles) then app.gym_id() end
$$;

-- The current gym if the superadmin has open, unexpired support access to it.
create function app.support_gym() returns uuid
language sql stable security definer set search_path = '' as $$
  select id from public.gyms
  where id = app.gym_id() and support_access_until > now() and app.is_superadmin()
$$;

create function app.member_id() returns uuid
language sql stable security definer set search_path = '' as $$
  select id from public.members
  where gym_id = app.gym_for('member') and user_id = app.user_id() and archived_at is null
$$;

create function app.coach_id() returns uuid
language sql stable security definer set search_path = '' as $$
  select id from public.coaches
  where gym_id = app.gym_for('coach') and user_id = app.user_id() and is_active
$$;

-- Members who are or were booked with, or assigned to, the signed-in coach.
create function app.client_ids() returns setof uuid
language sql stable security definer set search_path = '' as $$
  select member_id from public.sessions where gym_id = app.gym_id() and coach_id = app.coach_id()
  union
  select member_id from public.trainer_assignments where gym_id = app.gym_id() and coach_id = app.coach_id()
  union
  select member_id from public.booking_series where gym_id = app.gym_id() and coach_id = app.coach_id()
$$;

-- Logins that belong to members: member details, so hidden from the superadmin without support access.
create function app.is_member_login(p_user uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.gym_users where user_id = p_user and role = 'member')
$$;

-- A gym may only link a new login. Linking one that already belongs to another gym would expose it.
create function app.is_unlinked_login(p_user uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select not exists (select 1 from public.gym_users where user_id = p_user)
     and not exists (select 1 from public.users where id = p_user and is_superadmin)
$$;

revoke execute on all functions in schema app from public;
grant usage on schema app to repdesk_api;
grant execute on all functions in schema app to repdesk_api;
grant usage on schema public to repdesk_api;

-- ---------- What the API role may do at all ----------

grant select on all tables in schema public to repdesk_api;
revoke select on public.inbound_messages from repdesk_api;

grant insert on
  public.gyms, public.branches, public.gym_settings, public.saas_invoices, public.gym_users, public.members,
  public.coaches, public.password_setup_links, public.plans, public.memberships, public.freezes, public.charges,
  public.payments, public.payment_allocations, public.import_batches, public.import_rows, public.meta_apps,
  public.whatsapp_accounts, public.message_templates, public.reminder_rules, public.signup_links,
  public.coach_availability, public.coach_time_off, public.trainer_assignments, public.booking_series,
  public.sessions, public.documents, public.chunks, public.chat_threads, public.chat_messages
  to repdesk_api;
grant insert (id, auth_user_id, full_name, email, phone, must_change_password, temp_password_expires_at)
  on public.users to repdesk_api;
grant insert (gym_id, actor_user_id, action, entity_type, entity_id, details) on public.audit_log to repdesk_api;

grant update (name, status, suspended_at, logo_path, address, phone, opening_hours, support_access_until)
  on public.gyms to repdesk_api;
grant update (name) on public.branches to repdesk_api;
grant update (grace_days, renewal_rule, booking_cutoff_minutes, pt_fee_mode, send_from, send_until, block_booking_when_overdue)
  on public.gym_settings to repdesk_api;
grant update (amount, due_on, received_at, received_by, note) on public.saas_invoices to repdesk_api;
grant update (auth_user_id, full_name, email, phone, must_change_password, temp_password_expires_at, last_sign_in_at)
  on public.users to repdesk_api;
grant update (role, is_active) on public.gym_users to repdesk_api;
grant update (branch_id, user_id, full_name, phone, joined_on, whatsapp_consent_at, whatsapp_opted_out_at, archived_at)
  on public.members to repdesk_api;
grant update (branch_id, user_id, display_name, coach_type, monthly_pt_fee, session_minutes, is_active)
  on public.coaches to repdesk_api;
grant update (name, duration_value, duration_unit, fee, admission_fee, includes_pt, archived_at)
  on public.plans to repdesk_api;
grant update (starts_on, expires_on, agreed_fee, cancelled_at, cancel_reason) on public.memberships to repdesk_api;
grant update (starts_on, ends_on, reason) on public.freezes to repdesk_api;
grant update (discount_amount, discount_reason, voided_at, void_reason) on public.charges to repdesk_api;
grant update (voided_at, void_reason) on public.payments to repdesk_api;
grant update (mapping, status, confirmed_by, confirmed_at, undone_at) on public.import_batches to repdesk_api;
grant update (raw, status, errors, member_id) on public.import_rows to repdesk_api;
grant update (meta_app_id, app_secret_encrypted) on public.meta_apps to repdesk_api;
grant update (meta_app_id, waba_id, phone_number_id, access_token_encrypted, verify_token, status, display_name,
  display_phone, quality_rating, messaging_limit, last_verified_at, token_expires_at, first_webhook_at,
  disconnected_at, disconnected_by) on public.whatsapp_accounts to repdesk_api;
grant update (name, body, meta_template_id, status, rejection_reason) on public.message_templates to repdesk_api;
grant update (trigger, offset_days, send_time, language, is_on) on public.reminder_rules to repdesk_api;
grant update (is_active) on public.signup_links to repdesk_api;
grant update (status, reviewed_by, reviewed_at, reject_reason, member_id) on public.signup_requests to repdesk_api;
grant update (branch_id, weekday, start_time, end_time) on public.coach_availability to repdesk_api;
grant update (starts_at, ends_at, reason) on public.coach_time_off to repdesk_api;
grant update (coach_id, start_time, session_minutes, ends_on) on public.trainer_assignments to repdesk_api;
grant update (ends_on, status) on public.booking_series to repdesk_api;
grant update (coach_id, starts_at, ends_at, status, cancelled_at, cancelled_by) on public.sessions to repdesk_api;
grant update (title, storage_path, body, status) on public.documents to repdesk_api;
grant update (content, model_name) on public.chunks to repdesk_api;

grant delete on public.reminder_rules, public.coach_availability, public.coach_time_off, public.documents, public.chunks
  to repdesk_api;

-- ---------- Which rows ----------
-- S below means the superadmin with open support access.

-- gyms
create policy superadmin on public.gyms for all to repdesk_api
  using ((select app.is_superadmin())) with check ((select app.is_superadmin()));
create policy read on public.gyms for select to repdesk_api
  using (id = (select app.gym_for('owner', 'staff', 'coach', 'member')));
create policy owner_edit on public.gyms for update to repdesk_api
  using (id = (select app.gym_for('owner'))) with check (id = (select app.gym_for('owner')));

-- branches
create policy superadmin on public.branches for all to repdesk_api
  using ((select app.is_superadmin())) with check ((select app.is_superadmin()));
create policy read on public.branches for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff', 'coach', 'member')));

-- gym_settings
create policy superadmin on public.gym_settings for all to repdesk_api
  using ((select app.is_superadmin())) with check ((select app.is_superadmin()));
create policy read on public.gym_settings for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff', 'coach', 'member')));
create policy owner_edit on public.gym_settings for update to repdesk_api
  using (gym_id = (select app.gym_for('owner'))) with check (gym_id = (select app.gym_for('owner')));

-- saas_invoices, meta_apps, whatsapp_accounts: superadmin only
create policy superadmin on public.saas_invoices for all to repdesk_api
  using ((select app.is_superadmin())) with check ((select app.is_superadmin()));
create policy superadmin on public.meta_apps for all to repdesk_api
  using ((select app.is_superadmin())) with check ((select app.is_superadmin()));
create policy superadmin on public.whatsapp_accounts for all to repdesk_api
  using ((select app.is_superadmin())) with check ((select app.is_superadmin()));

-- gym_users
create policy superadmin on public.gym_users for all to repdesk_api
  using ((select app.is_superadmin())) with check ((select app.is_superadmin()));
create policy read on public.gym_users for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff'))
     or (user_id = (select app.user_id()) and gym_id = (select app.gym_for('coach', 'member'))));
create policy owner_add on public.gym_users for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner')) and role <> 'owner' and app.is_unlinked_login(user_id));
create policy staff_add on public.gym_users for insert to repdesk_api
  with check (gym_id = (select app.gym_for('staff')) and role = 'member' and app.is_unlinked_login(user_id));
create policy owner_edit on public.gym_users for update to repdesk_api
  using (gym_id = (select app.gym_for('owner')) and role <> 'owner')
  with check (gym_id = (select app.gym_for('owner')) and role <> 'owner');

-- users: app.guard_user() also protects is_superadmin and sign-in details
create policy self_read on public.users for select to repdesk_api using (id = (select app.user_id()));
create policy self_edit on public.users for update to repdesk_api
  using (id = (select app.user_id())) with check (id = (select app.user_id()));
create policy superadmin_read on public.users for select to repdesk_api
  using ((select app.is_superadmin()) and not app.is_member_login(id));
create policy superadmin_add on public.users for insert to repdesk_api
  with check ((select app.is_superadmin()) and not is_superadmin);
create policy superadmin_edit on public.users for update to repdesk_api
  using ((select app.is_superadmin()) and not app.is_member_login(id))
  with check ((select app.is_superadmin()));
create policy support_read on public.users for select to repdesk_api
  using (exists (select 1 from public.gym_users gu
                 where gu.user_id = users.id and gu.gym_id = (select app.support_gym())));
create policy gym_read on public.users for select to repdesk_api
  using (exists (select 1 from public.gym_users gu
                 where gu.user_id = users.id and gu.gym_id = (select app.gym_for('owner', 'staff'))));
create policy gym_add on public.users for insert to repdesk_api
  with check ((select app.gym_for('owner', 'staff')) is not null and not is_superadmin);

-- members
create policy desk_read on public.members for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy desk_add on public.members for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy desk_edit on public.members for update to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()))
  with check (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy coach_read on public.members for select to repdesk_api
  using (gym_id = (select app.gym_for('coach')) and id in (select app.client_ids()));
create policy self_read on public.members for select to repdesk_api
  using (gym_id = (select app.gym_for('member')) and id = (select app.member_id()));

-- coaches
create policy read on public.coaches for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff', 'member')) or (select app.is_superadmin())
     or (gym_id = (select app.gym_for('coach')) and id = (select app.coach_id())));
create policy owner_add on public.coaches for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner')));
create policy owner_edit on public.coaches for update to repdesk_api
  using (gym_id = (select app.gym_for('owner'))) with check (gym_id = (select app.gym_for('owner')));

-- password_setup_links
create policy desk_read on public.password_setup_links for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')));
create policy desk_add on public.password_setup_links for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner', 'staff')));

-- plans
create policy read on public.plans for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff', 'coach', 'member')) or gym_id = (select app.support_gym()));
create policy owner_add on public.plans for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner')) or gym_id = (select app.support_gym()));
create policy owner_edit on public.plans for update to repdesk_api
  using (gym_id = (select app.gym_for('owner'))) with check (gym_id = (select app.gym_for('owner')));

-- memberships
create policy desk_read on public.memberships for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy desk_add on public.memberships for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy desk_edit on public.memberships for update to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()))
  with check (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy self_read on public.memberships for select to repdesk_api
  using (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()));

-- freezes
create policy desk_read on public.freezes for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')));
create policy desk_add on public.freezes for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner', 'staff')));
create policy desk_edit on public.freezes for update to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff'))) with check (gym_id = (select app.gym_for('owner', 'staff')));
create policy self_read on public.freezes for select to repdesk_api
  using (gym_id = (select app.gym_for('member')) and membership_id in (select id from public.memberships));

-- charges: app.guard_charge() limits discounts and voids to the owner (voids also to S)
create policy desk_read on public.charges for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy desk_add on public.charges for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy owner_edit on public.charges for update to repdesk_api
  using (gym_id = (select app.gym_for('owner')) or gym_id = (select app.support_gym()))
  with check (gym_id = (select app.gym_for('owner')) or gym_id = (select app.support_gym()));
create policy self_read on public.charges for select to repdesk_api
  using (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()));

-- payments
create policy desk_read on public.payments for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy desk_add on public.payments for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy owner_void on public.payments for update to repdesk_api
  using (gym_id = (select app.gym_for('owner')) or gym_id = (select app.support_gym()))
  with check (gym_id = (select app.gym_for('owner')) or gym_id = (select app.support_gym()));
create policy self_read on public.payments for select to repdesk_api
  using (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()));

-- payment_allocations
create policy desk_read on public.payment_allocations for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy desk_add on public.payment_allocations for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner', 'staff')) or gym_id = (select app.support_gym()));
create policy self_read on public.payment_allocations for select to repdesk_api
  using (gym_id = (select app.gym_for('member')) and payment_id in (select id from public.payments));

-- import_batches, import_rows
create policy support on public.import_batches for all to repdesk_api
  using (gym_id = (select app.support_gym())) with check (gym_id = (select app.support_gym()));
create policy owner_read on public.import_batches for select to repdesk_api
  using (gym_id = (select app.gym_for('owner')));
create policy owner_confirm on public.import_batches for update to repdesk_api
  using (gym_id = (select app.gym_for('owner')) and status = 'imported')
  with check (gym_id = (select app.gym_for('owner')) and status = 'confirmed');
create policy support on public.import_rows for all to repdesk_api
  using (gym_id = (select app.support_gym())) with check (gym_id = (select app.support_gym()));
create policy owner_read on public.import_rows for select to repdesk_api
  using (gym_id = (select app.gym_for('owner')));

-- message_templates
create policy superadmin on public.message_templates for all to repdesk_api
  using ((select app.is_superadmin())) with check ((select app.is_superadmin()));
create policy desk_read on public.message_templates for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')));

-- reminder_rules
create policy read on public.reminder_rules for select to repdesk_api
  using (gym_id = (select app.gym_for('staff')) or (select app.is_superadmin()));
create policy owner on public.reminder_rules for all to repdesk_api
  using (gym_id = (select app.gym_for('owner'))) with check (gym_id = (select app.gym_for('owner')));

-- outbox, message_events: read only. inbound_messages has no policy, so nobody can read it yet.
create policy desk_read on public.outbox for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')));
create policy desk_read on public.message_events for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')));

-- signup_links, signup_requests
create policy read on public.signup_links for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')) or (select app.is_superadmin()));
create policy owner_add on public.signup_links for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner')));
create policy owner_edit on public.signup_links for update to repdesk_api
  using (gym_id = (select app.gym_for('owner'))) with check (gym_id = (select app.gym_for('owner')));
create policy desk_read on public.signup_requests for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff')));
create policy desk_edit on public.signup_requests for update to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff'))) with check (gym_id = (select app.gym_for('owner', 'staff')));

-- coach_availability, coach_time_off
create policy read on public.coach_availability for select to repdesk_api
  using (gym_id = (select app.gym_for('coach', 'member')));
create policy desk on public.coach_availability for all to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff'))) with check (gym_id = (select app.gym_for('owner', 'staff')));
create policy own on public.coach_availability for all to repdesk_api
  using (gym_id = (select app.gym_for('coach')) and coach_id = (select app.coach_id()))
  with check (gym_id = (select app.gym_for('coach')) and coach_id = (select app.coach_id()));
create policy read on public.coach_time_off for select to repdesk_api
  using (gym_id = (select app.gym_for('coach', 'member')));
create policy desk on public.coach_time_off for all to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff'))) with check (gym_id = (select app.gym_for('owner', 'staff')));
create policy own on public.coach_time_off for all to repdesk_api
  using (gym_id = (select app.gym_for('coach')) and coach_id = (select app.coach_id()))
  with check (gym_id = (select app.gym_for('coach')) and coach_id = (select app.coach_id()));

-- trainer_assignments
create policy desk on public.trainer_assignments for all to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff'))) with check (gym_id = (select app.gym_for('owner', 'staff')));
create policy own_read on public.trainer_assignments for select to repdesk_api
  using ((gym_id = (select app.gym_for('coach')) and coach_id = (select app.coach_id()))
      or (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id())));

-- booking_series, sessions: a member can only add their own, or cancel them
create policy desk on public.booking_series for all to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff'))) with check (gym_id = (select app.gym_for('owner', 'staff')));
create policy coach on public.booking_series for all to repdesk_api
  using (gym_id = (select app.gym_for('coach')) and coach_id = (select app.coach_id()))
  with check (gym_id = (select app.gym_for('coach')) and coach_id = (select app.coach_id())
              and member_id in (select app.client_ids()));
create policy member_read on public.booking_series for select to repdesk_api
  using (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()));
create policy member_add on public.booking_series for insert to repdesk_api
  with check (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()) and status = 'active');
create policy member_cancel on public.booking_series for update to repdesk_api
  using (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()) and status = 'active')
  with check (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()) and status = 'cancelled');

create policy desk on public.sessions for all to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff'))) with check (gym_id = (select app.gym_for('owner', 'staff')));
create policy coach on public.sessions for all to repdesk_api
  using (gym_id = (select app.gym_for('coach')) and coach_id = (select app.coach_id()))
  with check (gym_id = (select app.gym_for('coach')) and coach_id = (select app.coach_id())
              and member_id in (select app.client_ids()));
create policy member_read on public.sessions for select to repdesk_api
  using (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()));
create policy member_add on public.sessions for insert to repdesk_api
  with check (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()) and status = 'booked');
create policy member_cancel on public.sessions for update to repdesk_api
  using (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()) and status = 'booked')
  with check (gym_id = (select app.gym_for('member')) and member_id = (select app.member_id()) and status = 'cancelled');

-- documents, chunks
create policy owner on public.documents for all to repdesk_api
  using (gym_id = (select app.gym_for('owner'))) with check (gym_id = (select app.gym_for('owner')));
create policy member_read on public.documents for select to repdesk_api
  using (gym_id = (select app.gym_for('member')));
create policy owner on public.chunks for all to repdesk_api
  using (gym_id = (select app.gym_for('owner'))) with check (gym_id = (select app.gym_for('owner')));
create policy member_read on public.chunks for select to repdesk_api
  using (gym_id = (select app.gym_for('member')));

-- chat_threads, chat_messages: each person sees only their own
create policy own_read on public.chat_threads for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'member')) and user_id = (select app.user_id()));
create policy own_add on public.chat_threads for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner', 'member')) and user_id = (select app.user_id()));
create policy own_read on public.chat_messages for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'member')) and thread_id in (select id from public.chat_threads));
create policy own_add on public.chat_messages for insert to repdesk_api
  with check (gym_id = (select app.gym_for('owner', 'member')) and thread_id in (select id from public.chat_threads));

-- audit_log
create policy read on public.audit_log for select to repdesk_api
  using ((select app.is_superadmin()) or gym_id = (select app.gym_for('owner')));
create policy add on public.audit_log for insert to repdesk_api
  with check ((select app.is_superadmin()) or gym_id = (select app.gym_for('owner', 'staff', 'coach', 'member')));

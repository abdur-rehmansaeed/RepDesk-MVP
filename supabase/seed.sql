-- Fake demo data: the superadmin and two gyms, with at least one row in every gym table for each.
-- No logins and no passwords. Running it again changes nothing.
-- Ids are md5('<name>'), so tests can work them out (see backend/tests/tenant_isolation/conftest.py).

do $$
declare
  g text;
  n integer := 0;
  gym uuid;
  branch uuid;
  owner_id uuid;
  staff_id uuid;
  coach_user uuid;
  member_user uuid;
  m uuid;
  today date := (now() at time zone 'Asia/Karachi')::date;
begin
  if exists (select 1 from public.users where id = md5('superadmin')::uuid) then
    return;
  end if;

  insert into public.users (id, full_name, email, is_superadmin)
  values (md5('superadmin')::uuid, 'Demo Superadmin', 'superadmin@example.com', true);
  insert into public.audit_log (action, entity_type) values ('demo_data_created', 'platform');

  foreach g in array array['Iron House', 'Lahore Fitness'] loop
    n := n + 1;
    gym := md5(g || ':gym')::uuid;
    branch := md5(g || ':branch')::uuid;
    owner_id := md5(g || ':owner')::uuid;
    staff_id := md5(g || ':staff')::uuid;
    coach_user := md5(g || ':coach_user')::uuid;
    member_user := md5(g || ':member_user')::uuid;
    m := md5(g || ':member')::uuid;

    insert into public.gyms (id, name, phone) values (gym, g, '+92420000000' || n);
    insert into public.branches (id, gym_id, name) values (branch, gym, 'Main');
    insert into public.gym_settings (gym_id) values (gym);
    insert into public.saas_invoices (gym_id, period_month, amount, due_on)
    values (gym, date_trunc('month', today)::date, 5000, today + 7);

    insert into public.users (id, full_name, email, phone) values
      (owner_id, g || ' Owner', 'owner' || n || '@example.com', null),
      (staff_id, g || ' Staff', 'staff' || n || '@example.com', null),
      (coach_user, g || ' Coach', 'coach' || n || '@example.com', null),
      (member_user, g || ' Member', null, '+92300000000' || n);
    insert into public.gym_users (gym_id, user_id, role) values
      (gym, owner_id, 'owner'), (gym, staff_id, 'staff'), (gym, coach_user, 'coach'), (gym, member_user, 'member');

    insert into public.members (id, gym_id, branch_id, user_id, full_name, phone, joined_on) values
      (m, gym, branch, member_user, g || ' Member', '+92300000000' || n, today - 60),
      (md5(g || ':member2')::uuid, gym, branch, null, g || ' Second Member', '+92300000001' || n, today - 30);
    insert into public.coaches (id, gym_id, branch_id, user_id, display_name, coach_type, monthly_pt_fee)
    values (md5(g || ':coach')::uuid, gym, branch, coach_user, g || ' Coach', 'both', 8000);
    insert into public.password_setup_links (gym_id, member_id, token_hash, purpose, expires_at)
    values (gym, m, decode(md5(g || ':fake token'), 'hex'), 'setup', now() - interval '1 day');

    insert into public.plans (id, gym_id, name, duration_value, duration_unit, fee, admission_fee)
    values (md5(g || ':plan')::uuid, gym, 'Monthly', 1, 'month', 4000, 1000);
    insert into public.memberships (id, gym_id, member_id, plan_id, starts_on, expires_on, agreed_fee)
    values (md5(g || ':membership')::uuid, gym, m, md5(g || ':plan')::uuid, today - 10, today + 20, 4000);
    insert into public.freezes (gym_id, membership_id, starts_on, ends_on, reason)
    values (gym, md5(g || ':membership')::uuid, today + 5, today + 6, 'Travel');
    insert into public.charges (id, gym_id, member_id, membership_id, kind, amount, due_on)
    values (md5(g || ':charge')::uuid, gym, m, md5(g || ':membership')::uuid, 'membership', 4000, today - 10);
    insert into public.payments (id, gym_id, branch_id, member_id, amount, received_by, idempotency_key)
    values (md5(g || ':payment')::uuid, gym, branch, m, 2500, staff_id, md5(g || ':payment key')::uuid);
    insert into public.payment_allocations (gym_id, payment_id, charge_id, amount)
    values (gym, md5(g || ':payment')::uuid, md5(g || ':charge')::uuid, 2500);

    insert into public.import_batches (id, gym_id, file_name)
    values (md5(g || ':batch')::uuid, gym, 'demo-members.csv');
    insert into public.import_rows (gym_id, batch_id, row_number, raw, status)
    values (gym, md5(g || ':batch')::uuid, 1, '{"name": "Demo"}', 'valid');

    insert into public.meta_apps (id, gym_id, meta_app_id, app_secret_encrypted)
    values (md5(g || ':meta')::uuid, gym, 'demo-app-' || n, decode('00', 'hex'));
    insert into public.whatsapp_accounts
      (id, gym_id, meta_app_id, waba_id, phone_number_id, access_token_encrypted, verify_token, status, disconnected_at)
    values (md5(g || ':account')::uuid, gym, md5(g || ':meta')::uuid, 'demo-waba-' || n, 'demo-number-' || n,
      decode('00', 'hex'), 'demo', 'disconnected', now());
    insert into public.message_templates (id, gym_id, purpose, language, name, body)
    values (md5(g || ':template')::uuid, gym, 'receipt', 'en', 'receipt_en', 'Payment received. Thank you.');
    insert into public.reminder_rules (gym_id, trigger, offset_days, send_time, language, is_on)
    values (gym, 'expiry', -2, '10:00', 'en', false);
    insert into public.outbox (id, gym_id, member_id, template_id, to_phone, purpose, dedupe_key, status)
    values (md5(g || ':outbox')::uuid, gym, m, md5(g || ':template')::uuid, '+92300000000' || n, 'receipt', 'demo', 'cancelled');
    insert into public.inbound_messages (gym_id, account_id, member_id, from_phone, wa_message_id, body, received_at)
    values (gym, md5(g || ':account')::uuid, m, '+92300000000' || n, 'demo-message-' || n, 'Hello', now());
    insert into public.message_events (gym_id, outbox_id, status, occurred_at)
    values (gym, md5(g || ':outbox')::uuid, 'failed', now());

    insert into public.signup_links (id, gym_id, branch_id, code)
    values (md5(g || ':link')::uuid, gym, branch, 'demo-' || n);
    insert into public.signup_requests
      (gym_id, branch_id, link_id, plan_id, full_name, phone, starts_on, quoted_fee, consent_at, expires_at)
    values (gym, branch, md5(g || ':link')::uuid, md5(g || ':plan')::uuid, g || ' Visitor', '+92300000002' || n,
      today, 5000, now(), now() + interval '7 days');

    insert into public.coach_availability (gym_id, branch_id, coach_id, weekday, start_time, end_time)
    values (gym, branch, md5(g || ':coach')::uuid, 1, '09:00', '17:00');
    insert into public.coach_time_off (gym_id, coach_id, starts_at, ends_at)
    values (gym, md5(g || ':coach')::uuid, now() + interval '40 days', now() + interval '41 days');
    insert into public.trainer_assignments (id, gym_id, branch_id, coach_id, member_id, start_time, session_minutes, starts_on)
    values (md5(g || ':assignment')::uuid, gym, branch, md5(g || ':coach')::uuid, m, '10:00', 60, today);
    insert into public.booking_series
      (id, gym_id, branch_id, coach_id, member_id, weekdays, start_time, session_minutes, starts_on, ends_on, fee_mode)
    values (md5(g || ':series')::uuid, gym, branch, md5(g || ':coach')::uuid, m, array[1, 3], '18:00', 60,
      today, today + 14, 'separate');
    insert into public.sessions (id, gym_id, branch_id, coach_id, member_id, assignment_id, starts_at, ends_at)
    values (md5(g || ':session')::uuid, gym, branch, md5(g || ':coach')::uuid, m, md5(g || ':assignment')::uuid,
      (today + 1 + time '10:00') at time zone 'Asia/Karachi', (today + 1 + time '11:00') at time zone 'Asia/Karachi');

    insert into public.documents (id, gym_id, title, body, status, uploaded_by)
    values (md5(g || ':document')::uuid, gym, 'Gym rules', 'Bring a towel.', 'uploaded', owner_id);
    insert into public.chunks (gym_id, document_id, position, content)
    values (gym, md5(g || ':document')::uuid, 0, 'Bring a towel.');
    insert into public.chat_threads (id, gym_id, user_id, title) values
      (md5(g || ':owner thread')::uuid, gym, owner_id, 'Demo'),
      (md5(g || ':member thread')::uuid, gym, member_user, 'Demo');
    insert into public.chat_messages (gym_id, thread_id, role, content) values
      (gym, md5(g || ':owner thread')::uuid, 'user', 'Who is overdue?'),
      (gym, md5(g || ':member thread')::uuid, 'user', 'When does my plan expire?');
    insert into public.audit_log (gym_id, action, entity_type, entity_id) values (gym, 'demo_gym_created', 'gym', gym);
  end loop;
end $$;

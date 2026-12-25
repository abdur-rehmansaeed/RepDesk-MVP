-- Task 09: one fee per approved month, and weekly hours are set only by the coach.

-- As in 0026, with one addition: no new request, and so no new fee, while a month with this coach is running.
create or replace function app.request_training(p_member uuid, p_coach uuid) returns uuid
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid := app.gym_for('owner', 'staff', 'member');
  coach public.coaches;
  approved_until date;
  made uuid;
begin
  if gym is null or (app.gym_role() = 'member' and p_member is distinct from app.member_id()) then
    raise exception 'you cannot request training for this member' using errcode = 'insufficient_privilege';
  end if;
  perform 1 from public.members where gym_id = gym and id = p_member and archived_at is null for no key update;
  if not found then
    raise exception 'this member was not found' using errcode = 'restrict_violation';
  end if;
  if (select pt_fee_mode from public.gym_settings where gym_id = gym) <> 'separate' then
    raise exception 'training is part of the plan in this gym, so there is nothing to request' using errcode = 'restrict_violation';
  end if;
  select * into coach from public.coaches
    where gym_id = gym and id = p_coach and is_active and coach_type <> 'general';
  if not found then
    raise exception 'this coach does not take personal training bookings' using errcode = 'restrict_violation';
  end if;
  if exists (select 1 from public.training_requests
      where gym_id = gym and member_id = p_member and coach_id = p_coach and status = 'requested') then
    raise exception 'there is already an open request for this coach' using errcode = 'restrict_violation';
  end if;
  -- One fee per approved month: the next month can be requested only in the last 7 days of the latest one.
  select max(ends_on) into approved_until from public.training_requests
    where gym_id = gym and member_id = p_member and coach_id = p_coach and status = 'approved' and ends_on >= app.today();
  if app.today() < approved_until - 6 then
    raise exception 'training with this coach is already approved until %. The next month can be requested from %',
      to_char(approved_until, 'DD Mon YYYY'), to_char(approved_until - 6, 'DD Mon YYYY') using errcode = 'restrict_violation';
  end if;
  -- Otherwise the member would be charged twice while the owner still holds the first payment.
  if exists (select 1 from public.training_requests r
      join public.charges c on c.gym_id = r.gym_id and c.training_request_id = r.id
      where r.gym_id = gym and r.member_id = p_member and r.coach_id = p_coach and r.status = 'rejected'
        and app.charge_paid(c.gym_id, c.id) > 0) then
    raise exception 'an earlier request for this coach was rejected after a payment. The owner can still approve it'
      using errcode = 'restrict_violation';
  end if;
  insert into public.training_requests (gym_id, member_id, coach_id, requested_by)
    values (gym, p_member, p_coach, app.user_id()) returning id into made;
  if coach.monthly_pt_fee > 0 then
    insert into public.charges (gym_id, member_id, training_request_id, kind, description, amount, due_on)
      values (gym, p_member, made, 'personal_training', coach.display_name, coach.monthly_pt_fee, app.today());
  end if;
  return made;
end $$;

-- An older function that added a fee for each booking. The app no longer uses it.
revoke execute on function app.add_pt_charge(uuid) from repdesk_api;

-- ---------- Weekly hours ----------

-- The signed-in person's own coach profile. The owner and staff can have one too, without a second login.
create function app.own_coach_profile() returns uuid
language sql stable security definer set search_path = '' as $$
  select id from public.coaches
  where gym_id = app.gym_for('owner', 'staff', 'coach') and user_id = app.user_id() and is_active
$$;
revoke execute on function app.own_coach_profile() from public;
grant execute on function app.own_coach_profile() to repdesk_api;

-- Everyone in the gym can still read the hours. Days off keep their rules: coach, owner and staff.
drop policy desk on public.coach_availability;
drop policy own on public.coach_availability;
drop policy read on public.coach_availability;
create policy read on public.coach_availability for select to repdesk_api
  using (gym_id = (select app.gym_for('owner', 'staff', 'coach', 'member')));
create policy own_add on public.coach_availability for insert to repdesk_api
  with check (gym_id = (select app.gym_id()) and coach_id = (select app.own_coach_profile()));
create policy own_edit on public.coach_availability for update to repdesk_api
  using (gym_id = (select app.gym_id()) and coach_id = (select app.own_coach_profile()))
  with check (gym_id = (select app.gym_id()) and coach_id = (select app.own_coach_profile()));
create policy own_delete on public.coach_availability for delete to repdesk_api
  using (gym_id = (select app.gym_id()) and coach_id = (select app.own_coach_profile()));
-- Otherwise the owner could link a coach's profile to themselves and then set its hours. The app never does this.
revoke update (user_id) on public.coaches from repdesk_api;

-- ---------- One correction, agreed with the owner of this project on 25 Dec 2026 ----------

-- This member's booking of 25 Dec 2026 is older than approvals, and its fee is fully paid. The paid fee becomes an
-- approved month with the booking's own dates. No charge or payment is added or changed. Does nothing elsewhere.
do $$
declare
  paid public.charges;
  booking public.booking_series;
  made uuid;
begin
  select * into paid from public.charges
    where id = '5dc7f172-1248-475d-9620-7d1cd4aacf14' and voided_at is null and training_request_id is null for update;
  if not found or app.charge_paid(paid.gym_id, paid.id) < paid.amount - paid.discount_amount then
    return;
  end if;
  select * into booking from public.booking_series where gym_id = paid.gym_id and id = paid.booking_series_id;
  if (booking.starts_on, booking.ends_on) is distinct from ('2026-12-25'::date, '2027-01-24'::date) then
    raise exception 'the booking of this fee is not the expected one';
  end if;
  insert into public.training_requests (gym_id, member_id, coach_id, status, starts_on, ends_on, decided_at)
    values (booking.gym_id, booking.member_id, booking.coach_id, 'approved', booking.starts_on, booking.ends_on, now())
    returning id into made;
  update public.charges set training_request_id = made where id = paid.id;
  update public.booking_series set training_request_id = made where id = booking.id;
  update public.sessions set training_request_id = made where gym_id = booking.gym_id and series_id = booking.id;
  insert into public.audit_log (gym_id, action, entity_type, entity_id, details)
    values (booking.gym_id, 'training_approved', 'training_request', made, '{"by": "migration 0029, paid fee of an older booking"}');
end $$;

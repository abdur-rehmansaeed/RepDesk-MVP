-- A member could book a session that starts soon, cancel the booking, keep that session (it was too late to
-- cancel) and still have the fee removed. The fee now stays while any session of the booking stands.

create or replace function app.cancel_pt_charge(p_series uuid) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
begin
  update public.charges c set voided_at = now(), voided_by = app.user_id(), void_reason = 'Booking cancelled'
    from public.booking_series b
    where b.id = p_series and b.gym_id = app.gym_for('owner', 'staff', 'coach', 'member') and b.status = 'cancelled'
      and (app.gym_role() in ('owner', 'staff') or b.member_id = app.member_id() or b.coach_id = app.coach_id())
      and c.gym_id = b.gym_id and c.booking_series_id = b.id and c.voided_at is null
      and app.charge_paid(c.gym_id, c.id) = 0
      and not exists (select 1 from public.sessions s where s.gym_id = b.gym_id and s.series_id = b.id
        and s.status <> 'cancelled');
  return found;
end $$;

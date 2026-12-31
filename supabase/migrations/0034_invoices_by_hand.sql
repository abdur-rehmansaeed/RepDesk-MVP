-- The superadmin creates each gym's invoice by hand. The worker may not see or add invoices any more, so an
-- old copy of it cannot create them either: its other jobs go on.

drop policy worker_add on public.saas_invoices;
drop policy worker on public.saas_invoices;
revoke all on public.saas_invoices from repdesk_worker;

-- It read the monthly fee only for the invoices.
drop policy worker on public.gym_accounts;
revoke all on public.gym_accounts from repdesk_worker;

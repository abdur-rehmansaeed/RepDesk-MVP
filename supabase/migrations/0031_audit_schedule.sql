-- Task 11: from here on, audit log entries older than 24 hours are deleted for good, every hour, inside the database.
-- It does not need the API or the worker. A missed hour is caught up by the next run.
create extension if not exists pg_cron with schema pg_catalog;
select cron.schedule('delete-old-audit-entries', '0 * * * *', 'select app.delete_old_audit_entries()');

-- The first deletion.
select app.delete_old_audit_entries();

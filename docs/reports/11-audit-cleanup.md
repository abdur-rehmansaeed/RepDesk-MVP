# Task 11: audit log kept for 24 hours

## 1. Result

- Audit log entries older than 24 hours are deleted for good, every hour, inside Supabase. It works with the PC, API and
  worker off. New events are still recorded.
- **Entries deleted the first time: 309** (25 Dec 2026, 23:43). The log went from 867 to 558. The count shown for approval
  was 307; a few more passed 24 hours before it ran.
- **First hourly run:** 26 Dec, 00:00, succeeded. No entry older than 24 hours was left.
- **The browser tests were not run on the final version**, as you asked. See section 4.

## 2. How it works

- An entry is deleted when it is between 24 and 25 hours old. A missed hour is caught up by the next run.
- Nobody can edit an entry or choose what is deleted. The app, its users and the worker cannot run the cleanup.
- Only the table `audit_log` is cleaned, support access entries included. Session changes, message delivery, payments, fees
  and members stay.
- **Lost after a day:** who archived or deleted a member, reset a password, or changed a phone number, settings or hours,
  and when support access was opened. Payments, voids and discounts still name the person.

## 3. Files changed

| File | Change |
|---|---|
| `supabase/migrations/0030_audit_cleanup.sql` | The protection rule and the cleanup function (applied) |
| `supabase/migrations/0031_audit_schedule.sql` | The hourly job and the first deletion (applied) |
| `frontend/components/settings/activity.tsx` | "Shows the last 24 hours." |
| `backend/tests/tenant_isolation/test_rules.py` | 6 new tests |
| `frontend/e2e/desk.spec.ts`, `dashboard.spec.ts`, `schedule.spec.ts` | The three unreliable tests from report 10 |
| `docs/decisions.md`, `schema.md`, `architecture.md` | The decision and the new job |
| `docs/CLAUDE.md` | Plans, questions and reports always go in the reply |

## 4. Tests

- **Backend, 266 tests: 264 passed, 1 failed, 1 skipped.** The skipped one makes paid AI calls.
- **The failure:** `test_only_the_owner_moves_a_member_to_another_coach`. It makes a session that began 2 minutes ago and ran
  at about 00:01, so the session fell on the day before the approval. It passed when run again at 00:15. It can fail in
  the first minutes after any midnight. It has nothing to do with the audit log, and I did not change it.
- **Local checks of the migrations:** 43 and 5, all passed.
- **Other tables:** the function deletes only from `audit_log`, and nothing links to that table. In the local check the
  other 39 tables kept their number of records. In the real database Iron House and Lahore Fitness had the same numbers in
  the 13 kinds of record I count. A count of every table just before the deletion failed, so there is none to compare.
- **Browser tests:** not run after the last changes (the Activity text and one check for it). Those passed only the type and
  style checks. Before that, three at a time: 16 passed and 4 ran out of time while the PC was at 100%. Those 4 then passed
  two at a time. There has been no single run with all 20 passing since the fixes.

## 5. The three browser tests

- **Discount:** makes its own member, so it no longer meets the limit of one year ahead.
- **Dashboard numbers:** if another test adds data in between, both numbers are read again. They must still be equal.
- **New time between coach and member:** the schedule tests run one after another, as they share a member and coach.

## 6. How to test

1. Sign in as an owner and open Settings > Activity. It says "Shows the last 24 hours." and nothing is older than about a day.
2. Change something, such as a plan, and open Activity again. The change is at the top.
3. In Supabase, open the SQL Editor and run these. The first shows the hourly runs, the second must be 0 just after a run:

```sql
select status, start_time from cron.job_run_details order by start_time desc limit 5;
select count(*) from audit_log where created_at < now() - interval '24 hours';
```

4. When you are done with the frontend, run `npx playwright test` in `frontend`.

## 7. Suggestions (not implemented)

- The superadmin's Support access card says "The owner can see each time it is used". That is now true for one day only.
- Make the midnight test independent of the time of day.
- Before real gyms use this project, check that one day of history is enough for disputes about who changed what.

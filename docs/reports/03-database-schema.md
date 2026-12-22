# Task 03: Database schema report

## 1. Summary

The full schema is on the development project: 36 tables, access rules on every one, and demo data for
two gyms. The API now signs in as `repdesk_api`, a restricted role that cannot bypass those rules. All
seven "Done when" items pass, and your nine changes are in. Nothing was committed.

## 2. What was built

- **Schema:** 11 migrations following the scope's order, and fake demo data with no logins or passwords.
- **Access rules (RLS):** the API says who the user is and which gym they are in. The database looks up
  their role itself and decides what they can see and change.
- **Your nine changes:** superadmin flag protection, allocation limits, voidable charges, no overlapping
  memberships, import undo, timed support access, coach profiles for owners and staff, a fixed audit
  log actor, and the reserved words.
- **Connection code:** `backend/app/core/db.py` sets the caller's identity inside each transaction.
- **Tests:** 48 database tests that connect as `repdesk_api` and roll back every change.

## 3. Files created or changed

- **Created:** `supabase/migrations/0001` to `0011`, `supabase/seed.sql`, `supabase/config.jsonc`,
  `supabase/.gitignore`, `backend/app/core/db.py`, `backend/tests/tenant_isolation/` (`conftest.py`,
  `test_isolation.py`, `test_rules.py`), `docs/schema.md`, `docs/reports/03-database-schema.md`
- **Changed:** `backend/requirements.txt`, `docs/architecture.md`, `docs/setup.md`
- **Changed by you, not tracked by Git:** `DATABASE_URL` in `backend/.env`

## 4. Commands to run

Backend tests, from the main folder:

```powershell
cd backend
.\.venv\Scripts\python -m pytest
```

See whether any migration is waiting, from the main folder:

```powershell
npx supabase@3.7.0 db push --remote --dry-run
```

Everything else is in `docs/setup.md`.

## 5. Verification results

| # | Done when | Result | Evidence |
|---|---|---|---|
| 1 | Migrations and seed apply | Pass | All 11 migrations and the seed applied. A new dry run says the database is up to date. |
| 2 | Every table has RLS | Pass | 36 of 36 tables. |
| 3 | The API role cannot bypass RLS; gym A cannot touch gym B | Pass | Owner, staff, coach and member of each gym tried to read, add, edit and delete the other gym's rows in every gym table. All refused, also when claiming to be in the other gym. |
| 4 | Same name gives different slugs; slugs are permanent | Pass | `iron-house`, `iron-house-2`, `iron-house-3`. Changing one is refused. |
| 5 | Overlapping bookings, editing a payment and editing the audit log are refused | Pass | Refused for the API role. Payment and audit log edits were also refused for the database admin. |
| 6 | Existing tests, lint and builds pass | Pass | Backend: 49 tests including the health test, Ruff clean. Frontend: 2 tests, ESLint clean, build succeeded. API and worker start. |
| 7 | No secret in any file Git would track | Pass | The secret key, connection string and API role password were not found in any of the 80 files checked. |

**Tests for your changes:** 1, 2, 3, 4 and 8 have tests as you asked. So do 5, 6 and 7.

**No test data left:** the row counts the API role can see were the same before and after the tests.

**The isolation tests work:** with a hole opened on purpose, in a trial that was rolled back, they failed
as they should.

**Not tested:** many people booking the same slot at the same moment (the scope's 100-attempt test).
The rule is in the database, but the test belongs with the booking feature.

## 6. Decisions made

- **Import undo is stricter than you asked.** It is also refused if an imported member has a newer charge
  or membership. Otherwise those would be left on an archived member.
- **Member logins are hidden from the superadmin without support access,** because the `users` table holds
  their names and phone numbers.
- **A gym can add only new logins.** Linking one that belongs to another gym would show its details to
  the second gym.
- **Nobody can set `is_superadmin` through the API,** not even a superadmin.
- **Support access needs an end time,** but there is no maximum length.
- **A freeze can move a later renewal** in the same transaction, so your no-overlap rule does not block it.
- **The database tests stop at once** if `DATABASE_URL` uses any role except `repdesk_api`.
- **Deleted `supabase/README.md`,** which the Supabase CLI had just generated, to keep docs in `docs/`.

## 7. Issues and risks

- **The tests first ran as the database admin,** because `DATABASE_URL` had not been changed yet. Every
  change was rolled back and the demo data was intact. The stop described above prevents a repeat.
- **The Supabase CLI labels this project "production".** Its reference is the development project you
  gave in Task 01. Production needs its own project, without the demo data.
- **The API is trusted to say who the user is.** The database limits what that user can do, but sign-in
  must verify them correctly.
- **`SUPABASE_SECRET_KEY` can still bypass RLS.** Nothing uses it yet, and it must stay on the server.
- **One Supabase security warning seen:** it is about `rls_auto_enable`, a function that was in the
  project before this task. I left it alone.
- **Some access is still closed:** the worker, WhatsApp webhooks, public signup and finding a login before
  sign-in. Each needs a small migration with its feature.

## 8. What I need to do

1. Keep the `repdesk_api` password in your password manager.
2. Review and commit the changes when you are ready.

## 9. Suggestions (not implemented)

- Limit support access to a maximum length, for example 24 hours.
- Turn off Supabase's Data API for this project, since only the backend reads data.
- Create the production project before the first pilot gym.

## 10. Open questions

1. Has phone and password sign-in been proven on Supabase? The scope says to check it before building on it.
2. How should a member who joins a second gym be linked to their existing login?
3. When a personal training booking is cancelled, should its unpaid charge be voided?

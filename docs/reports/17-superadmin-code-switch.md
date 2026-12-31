# Task 17: Turn off the superadmin authenticator step, final report

30 Dec 2026. Branch `staging`. Nothing is committed.

## 1. Summary

The superadmin now signs in with email and password only and lands on the superadmin screens. One setting,
`SUPERADMIN_MFA`, controls the step. It is `false` in the local `backend/.env`. If it is missing or `true`, the
step is on. "Off" works only when `APP_ENV` is `development`; anywhere else the API and worker refuse to start and say why.

## 2. Root cause

Not a bug. The backend required a code for every superadmin action, so the account had to pass the QR page first.

## 3. Files created or changed

| File | Change |
|---|---|
| `backend/app/core/config.py` | The setting and the development-only check. Startup errors no longer print setting values |
| `backend/app/core/permissions.py` | One rule, `needs_mfa`, used by every superadmin endpoint |
| `backend/app/modules/accounts/router.py` | Sign-in and password change use the same rule |
| `frontend/app/login/code/page.tsx` | Asks the backend first, and moves on if no code is needed |
| `backend/.env.example`, `backend/.env` | The setting (`true` in the example, `false` locally). `.env` is not in Git |
| `backend/tests/unit/test_config.py` (new), `test_access.py`, `test_accounts.py`, `conftest.py` | Tests with the step on and off |
| `frontend/e2e/helpers.ts` | The superadmin browser test works either way |
| `docs/architecture.md`, `setup.md`, `guides.md`, `decisions.md` | The setting, and how to turn the step back on |

`frontend/package-lock.json` was already marked as changed before this task, by line endings only.

## 4. Database changes and migrations

None, and no Supabase settings changed. The browser tests added made-up records to the "Test" gyms and one new test gym.

## 5. Tests

| Check | Result |
|---|---|
| Backend, full suite (275) | 271 passed, 3 failed, 1 skipped (the paid AI questions) |
| Browser tests, step off, Edge at phone width | 20 of 20 passed in 4 minutes |
| Step on, in a browser, with Supabase's authenticator replies faked | QR page shown; `/admin/gyms` sends back to it; an owner is sent home |
| Starting the API with `APP_ENV=production` and the step off | Refused with a clear message, no secrets shown |
| Web types, lint, 6 unit tests, build; backend lint and format | Passed |

The 3 failures do not come from this task:

- `test_demo_data_covers_every_gym_table` also fails on the last commit. It expects demo audit entries, but those
  are deleted after 24 hours since Task 11.
- `test_dues_reminders_tell_unpaid_from_part_paid` fails now and then, also on the last commit. The likely
  cause is the running worker, which can queue the reminder first.
- `test_deleting_a_member_removes_their_notes` waited too long for a lock while tests ran side by side. It passed all
  4 times when run again.

**Not run:** entering a real 6-digit code. Opening the real QR page would have deleted the superadmin's unfinished
authenticator in Supabase. The backend side is covered by tests.

## 6. How to test

1. Superadmin: sign in at `/login`. You land on Gyms with no QR code. Open a gym and Analytics.
2. Superadmin: open `/login/code`. You are sent to Gyms.
3. Owner, staff, coach and member: sign in as before. Nothing changed for them.

## 7. Not done, issues and risks

- With the step off, the password alone opens every gym's administration, and the data is online in Supabase.
- The unfinished authenticator stays in Supabase. It does nothing, and the QR page replaces it when the step is back on.
- The browser for Playwright is not installed on this PC, so the tests used Edge.

## 8. What you need to do next

1. Refresh the browser and do the steps in section 6. The running API reloaded itself and already works this way;
   restarting the API and worker is optional and makes sure both use the final code.
2. Commit when you are happy.
3. To turn the step back on: set `SUPERADMIN_MFA=true` or remove the line, then restart the API.

## 9. Suggestions (not implemented)

- Fix the two unreliable tests: create the audit entry inside the test, and keep the worker out of the test gym.
- Turn the step back on before real gym data is added.

## 10. Open questions

None.

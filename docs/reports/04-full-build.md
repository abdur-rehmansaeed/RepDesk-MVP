# Task 04: Full build report (Stages 2 to 14)

## 1. Summary

RepDesk is built and running on your PC: all screens for the superadmin, owner, staff, coach and member work, at
phone width too. All tests, lint and builds pass from a clean install. WhatsApp is **in practice mode only**:
nothing reaches a phone, and the real Meta code has never run against Meta. Nothing is committed.

Not met: import on a real gym's file, real WhatsApp, and a setup test on a new empty database. As you decided,
the backup drill, hosting, terms and privacy notice come later.

## 2. What was built

| Stage | Built | Exit condition |
|---|---|---|
| [2](04-stage-02.md) Sign-in | One login page, roles, temporary passwords, superadmin code | Met |
| [3](04-stage-03.md) Superadmin | Gyms, owners, invoices, suspend, 24-hour support access | Met |
| [4](04-stage-04.md) Gym setup | Profile, logo, plans, staff, coaches, rules | Met |
| [5](04-stage-05.md) Members | List, search, member page, member portal, export | Met |
| [6](04-stage-06.md) Fees | Renewals, part payments, discounts, freezes, receipts, daily cash | Met |
| [7](04-stage-07.md) Import | Excel or CSV, column matching, checks, undo, owner confirms | Partly: no real gym file |
| [8](04-stage-08.md) WhatsApp | Connection, templates, reminders, receipts, replies, opt-out | Partly: practice mode |
| [9](04-stage-09.md) Signup | Poster, public form, approval, welcome message | Practice mode |
| [10](04-stage-10.md) Coaches | Hours, days off, assigned trainers, calendar | Met |
| [11](04-stage-11.md) Booking | Single and month-long bookings, no double booking, training fees | Met |
| [12](04-stage-12.md) Dashboards | Owner's Today page, superadmin analytics | Met |
| [13](04-stage-13.md) Assistant | Gym documents, answers in English and Roman Urdu, fixed read-only tools | Met |
| [14](04-stage-14.md) Hardening | Security review, load test, user guides | Partly: the rest comes later |

## 3. Files created or changed

About 190 files, all inside the main folder.

- **`backend/app`:** all modules, sign-in and access checks, and the worker's jobs. `worker/ingestion.py` became
  `worker/documents.py`.
- **`backend/scripts/create_test_accounts.py`:** makes the test logins.
- **`backend/tests`, `frontend/e2e`:** API, database and browser tests.
- **`frontend`:** all pages and shared parts. The 12 placeholder pages were replaced by pages under the gym's address.
- **`supabase/migrations`:** `0012` to `0024`, all applied. `seed.sql`: small additions.
- **`docs`:** decisions, progress, [user guides](../guides.md), stage reports, and updated architecture, setup and
  schema.
- **Env files:** the approved values were added to `backend/.env`, and the publishable key to `frontend/.env.local`.

The added packages, with reasons, are in [architecture.md](../architecture.md).

## 4. Commands to run

The API, worker and web app are running now. To stop them, ask me in this session.

To start again, use one terminal for each, from the main folder. Ctrl+C stops it.

```powershell
cd backend; .\.venv\Scripts\python -m app.main
```

```powershell
cd backend; .\.venv\Scripts\python -m app.worker
```

```powershell
cd frontend; npm run dev
```

After changing backend code, restart the API and worker: automatic reload did not work on this PC.

All tests (backend about 15 minutes):

```powershell
cd backend; .\.venv\Scripts\python -m pytest
```

```powershell
cd frontend; npm test; npm run lint; npm run build; npx playwright test
```

## 5. Verification results

**From a clean install, in separate copies**

| Check | Result |
|---|---|
| Backend tests | 213 passed, 1 skipped (the paid AI questions, run separately) |
| Backend lint and format | Passed |
| Web types, lint, 6 unit tests, build | Passed |
| Known package problems (npm audit) | 0 |

**Against the running system**

| Check | Result |
|---|---|
| 14 browser tests at 375 px width | All passed. In the last full run 13 passed; the assistant test failed because an earlier failed run had left a text with another price. The test now clears that, and passed when run again |
| All 9 demo logins | All sign in. The eight gym logins get the right role and are refused by the other gym and the superadmin area |
| Assistant, 50 questions with the real model | 49 right, no private data leaked. Run before the last security fixes, which did not touch its answers |
| 100 people booking one slot at once | Exactly one booking |
| 2,000 members | Dashboard 1.5 s, most screens about 1 s |
| Secrets in files Git can see, or in the web build | None found |

**Not tested:** real WhatsApp, a real gym's file, a real phone camera, a real phone, a new empty database.

**Correction:** three stage reports claimed more than was run. The access test missed some endpoints in Stages 2
and 3, and my script skipped 7 test files in Stage 8. Both are fixed, and everything passes now.

## 6. Decisions made

The full list is in [progress.md](../progress.md). The ones you are most likely to notice:

- The desk makes the first booking for a coach's new client, because coaches see only their own clients.
- Staff see today's cash that they took, but no income totals.
- The training fee stays if any session of a cancelled booking still takes place.
- Uploaded documents keep only their text, not the file.
- The assigned trainer is shown under Schedule, not on the member's page.
- Limits for the assistant: 30 questions a person a day, 100 document changes a gym a day.

## 7. Issues and risks

- **WhatsApp:** expect fixes when a real number is connected. Do not switch real sending on with the test data: its
  phone numbers are made up and could belong to someone.
- **Password guessing:** our limit of 5 wrong passwords can be avoided by calling Supabase directly. Only
  Supabase's own limit applies there.
- **Assistant and privacy:** when someone asks about them, names and dues go to Google. Use a paid Gemini plan and
  a privacy notice before real members use it.
- **Assistant quality:** Google wrongly blocks a few harmless questions and is sometimes too busy. If two gym
  documents disagree, it may pick either.
- **Speed:** 25 people at once wait about 2.7 s, partly because this PC is far from the database, which allows only
  15 connections.
- **Hosting:** the sign-in limits need the visitor's real address, so the proxy must be set up for that.
- **`ENCRYPTION_KEY`:** without it, saved WhatsApp connections cannot be read.
- **Test data stays:** gyms named "Test ..." and their logins, because nothing may be deleted. The first worker run
  also cancelled old waiting demo messages.

## 8. What I need to do

1. Test at http://localhost:3000/login. The password for all accounts is `TEST_ACCOUNT_PASSWORD` in `backend/.env`.

| Role | Iron House | Lahore Fitness |
|---|---|---|
| Superadmin | `superadmin@example.com` (all gyms) | |
| Owner | `owner1@example.com` | `owner2@example.com` |
| Staff | `staff1@example.com` | `staff2@example.com` |
| Coach | `coach1@example.com` | `coach2@example.com` |
| Member | `0300 0000001` | `0300 0000002` |

The superadmin needs an authenticator app, and scans a code at the first sign-in.

2. Go through this checklist:
   - Owner: add a plan, add a member, renew with part payment, print the receipt, void a payment.
   - Staff: create a member's login and sign in with the temporary password in a private window.
   - Owner: open **Members > Signups > Print posters**, open the poster's link on another tab, sign up, approve.
   - Coach: set hours. Member: book a month and cancel one session.
   - Owner: add gym information, then ask as a member in Roman Urdu.
   - Superadmin: create a gym, open support access, import a file.
   - Change `iron-house` to `lahore-fitness` in the address. It must be refused.
3. Save a copy of `ENCRYPTION_KEY` in a password manager.
4. In Supabase, under **Authentication**, raise the minimum password length and check the rate limits.
5. Commit when you are happy.
6. For real WhatsApp: a Meta business account, a number and a public https address.

## 9. Suggestions (not implemented)

- Let the owner switch off or replace the signup link.
- Tell the owner when two gym documents disagree.
- Start everything with one command.
- Host the API near the database.

## 10. Open questions

None that block testing. For later: which gym will provide the first real file and WhatsApp number?

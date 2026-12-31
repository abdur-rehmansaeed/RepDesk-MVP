# Progress: Task 04 (full build)

To continue in a new session: read this file, then [decisions.md](decisions.md). Phase 1 is finished and the user wrote "start". Do not ask again.

Before the build, all settings were verified by running: phone and email sign-in, public sign-up off,
Data API off, authenticator codes, and both keys.

| Stage | Status |
|---|---|
| 2 Sign-in and roles | Done |
| 3 Superadmin | Done |
| 4 Gym setup | Done |
| 5 Members | Done |
| 6 Fees | Done |
| 7 Import | Done. Not tried on a real gym file |
| 8 WhatsApp | Done in practice mode. Real Meta code untested |
| 9 Signup | Done in practice mode |
| 10 Coaches | Done |
| 11 Booking | Done |
| 12 Dashboards | Done |
| 13 Assistant | Done |
| 14 Hardening | Done except what was decided for later |
| Task 20 | Edge case fixes, check-in and owner analytics. Checklist: `reports/20-progress.md` |

**Next:** the user tests on localhost and commits. The reports of Tasks 01 to 15
were removed in Task 16; the written ones are still in the Git history.

## Decisions made while building

- Changing a password always asks for the current one, also right after a temporary password.
- Browser tests use Playwright's own browser, at 375 px width.
- API tests run real requests against the development database in one transaction that is rolled back.

- A gym's first invoice is for the month after it was created. (Since Task 20 invoices are created by hand.)
- Browser tests use a lasting gym named "Test Browser", made by `scripts/create_test_accounts.py`.
- Early versions of the access test missed the endpoints inside included routers, so Stages 2 and 3 were
  covered less than reported. It now compares itself with the API's own list. All endpoints pass.
- "Test Load" (2,000 members) is for measuring speed.
- The desk makes a coach's first booking with a new client, because coaches see only their own clients.
- The assigned trainer is shown under Schedule, not on the member's page.
- A conversation is a message from someone who had not written in the last 24 hours. Analytics cover this month.
- Staff see no income or outstanding total on their dashboard, but can see payments and the cash they took today.
- Uploaded documents keep only their text. Limits: 100 per gym, 100 changes a day, 10 MB, 300 pages.
- Each person has one running chat, with a "New chat" button. The daily limit covers 24 hours from the first question.
- The worker's tests use a lasting gym named "Test Messages".
- A gym that never connected WhatsApp queues nothing. After a disconnect, messages wait.

## Skipped or not met

- One test command was blocked by a safety check because it deleted old log files. The deletion was dropped.
- WhatsApp was never tried with a real Meta account.
- WhatsApp's real webhook needs a public https address.
- Migrations and demo data were not tried on a new empty database. That needs a second Supabase project.
- Import was not tried on a real gym's file.
- Password guessing directly at Supabase is limited only by Supabase itself.
- Backup drill, hosting, terms and privacy notice: later, as decided.

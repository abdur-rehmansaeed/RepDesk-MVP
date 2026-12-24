# Progress: Task 04 (full build)

To continue in a new session: read this file, then [decisions.md](decisions.md), then the last stage
report in `reports/`. Phase 1 is finished and the user wrote "start". Do not ask again.

Before the build, all settings were verified by running: phone and email sign-in, public sign-up off,
Data API off, authenticator codes, and both keys.

| Stage | Status |
|---|---|
| 2 Sign-in and roles | Done, [report](reports/04-stage-02.md) |
| 3 Superadmin | Done, [report](reports/04-stage-03.md) |
| 4 Gym setup | Done, [report](reports/04-stage-04.md) |
| 5 Members | Done, [report](reports/04-stage-05.md) |
| 6 Fees | Done, [report](reports/04-stage-06.md) |
| 7 Import | Done, [report](reports/04-stage-07.md). Not tried on a real gym file |
| 8 WhatsApp | Done in practice mode, [report](reports/04-stage-08.md). Real Meta code untested |
| 9 Signup | Done in practice mode, [report](reports/04-stage-09.md) |
| 10 Coaches | Done, [report](reports/04-stage-10.md) |
| 11 Booking | Done, [report](reports/04-stage-11.md) |
| 12 Dashboards | Done, [report](reports/04-stage-12.md) |
| 13 Assistant | Done, [report](reports/04-stage-13.md) |
| 14 Hardening | Done except what was decided for later, [report](reports/04-stage-14.md) |

**Next:** the user tests on localhost and commits. The full report is
[04-full-build.md](reports/04-full-build.md).

## Decisions made while building

- Changing a password always asks for the current one, also right after a temporary password.
- Browser tests use the Edge already on the PC, at 375 px width.
- API tests run real requests against the development database in one transaction that is rolled back.

- A gym's first invoice is for the month after it was created.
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

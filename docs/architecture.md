# Architecture

Updated in every task. Last update: Task 20 part B, 2026-12-31.

## Parts

| Part | Folder | What it does |
|---|---|---|
| Web app (Next.js) | `frontend` | All screens, for every role |
| API (FastAPI) | `backend/app` | Every rule and permission. The only thing the web app talks to, apart from renewing its session |
| Worker (Python) | `backend/app/worker` | Reminders, WhatsApp sending, calendar, documents |
| Database (Supabase Postgres) | `supabase` | Data and access rules. See [schema.md](schema.md) |
| Supabase Auth and Storage | – | Logins and authenticator codes; gym logos in the private bucket `gym-files` |
| Gemini | – | The assistant's answers and search. Only made-up data so far |
| Meta WhatsApp | – | Written but switched off. `WHATSAPP_MODE=fake` sends nothing |

### Folders

```text
frontend/app/          pages: login, admin (superadmin), join (poster form), [gym] (everything else)
frontend/components/   shared parts; ui.tsx is the design kit, shell.tsx the side menu and top bar,
                      more.tsx the "More" menu, icons.tsx the menu icons (our own SVG)
frontend/lib/          API client, session, formats, types
frontend/e2e/          browser tests, mostly at phone width
backend/app/core/      settings, sign-in tokens, access checks, errors, limits, logs, encryption, storage
backend/app/modules/   one folder per business area, each with its endpoints
backend/app/worker/    the worker's jobs
backend/scripts/       create_test_accounts (development only)
backend/tests/         api (real requests), tenant_isolation (database rules)
supabase/migrations/   the schema, in order
docs/                  all documentation; task reports in reports/ (from Task 16 on)
```

### API modules

| Module | Contents |
|---|---|
| accounts | Sign-in, own name, contact number and password, temporary passwords |
| gyms | `admin` (superadmin), `router` (profile, settings), `staff` |
| plans, members, fees | Plans; members, portal and import; renewals, payments, freezes, receipts, cash |
| checkins | Checking members in at the desk, exercise type, undoing |
| whatsapp | `admin` (connection), `webhook` (from Meta), `router` (messages and rules), `messages` (texts), `meta` (real and practice sender) |
| signup | Poster, public form, approval |
| coaches, booking | Hours, days off, assigned trainers; calendar and training bookings |
| training | Requests for a personal trainer, and the owner's approval |
| reports | `router`: Today page, superadmin analytics. `analytics`: the owner's analytics of their gym |
| assistant | `ai` (provider), `documents`, `knowledge` (search), `tools` (fixed questions), `router` (chat) |

### Web addresses

| Who | Pages |
|---|---|
| Everyone | `/login` `/login/code` `/change-password` (first sign-in) `/join/<code>` |
| Superadmin | `/admin/gyms` `/admin/gyms/<id>` `/admin/analytics` `/admin/account` |
| Owner | `/<gym>/dashboard` `check-in` `members` `fees` `schedule` `messages` `analytics` `assistant` `settings` `account` |
| Staff | The same without `analytics`, `assistant` and `settings` |
| Coach | `/<gym>/coach/schedule` `account` |
| Member | `/<gym>/me` `book` `chat` `account` |

### Look and layout

- **Colours** are in `frontend/app/globals.css` and nowhere else: one list for light, one for dark. The three
  `accent` lines and `on-accent` re-brand the app. Components use the names (`bg-surface`, `text-bad`), never a colour code.
- **Dark mode** is `data-theme="dark"` on the page. `lib/theme.ts` keeps the choice in the browser's local storage,
  and a small script in the page's head sets it before anything is drawn. Printing is always light.
- **`Shell`** draws the black side menu (a bottom bar on phones) and the top bar with the page name, the moon or
  sun button and the account menu.
- **Cards**: `Section`, `Rows`, `Empty` and `Card` bring their own card, except inside another card or a dialog.
- **Weak internet**: when loading again fails, `useApi` keeps what is on screen and `Loaded` adds a note. A `Dialog` cannot be
  closed while something in it is being saved, so a new password is never lost. A form that adds money or a person sends a
  `key`, so pressing again after a lost answer adds nothing twice.
- **The day** comes from `useToday`, which changes at midnight in Pakistan and loads Today and Fees again.
- **Cash chart**: `money` in the dashboard's reply, with its 14 days, is filled in only for the owner. Staff get
  `null`, and coaches and members are refused the whole reply.

- **Charts** are `BarChart` and `Shares` in `components/bar-chart.tsx`, drawn with plain HTML. One colour, one scale, and every
  bar can be read with the mouse, a tap or the keyboard.

### Check-in and analytics

- **Check-in** is one request. If the membership is not running, or the member was checked in earlier today, the API answers
  409 with the reason, and the screen asks. The second request says which warnings were seen, so a new one is never skipped.
- **Analytics** is one database query for the chosen days, in Pakistan time. It returns the check-ins, sessions and coaches of
  every hour of the week. `frontend/lib/analytics.ts` works out the busy and quiet times from that.

## How a request works

1. The person signs in through the API. The browser keeps the session and sends its token each time.
2. The API verifies the token and opens a transaction as `repdesk_api`, which cannot skip the access rules.
3. The database finds the person, their gym and their role. The gym in the address must match.
4. The endpoint's type (`Owner`, `Desk`, `Coach`, `Member`...) refuses other roles, people who must still set
   their own password, and suspended gyms.
5. Row Level Security limits every query to what that person may see. Everything is saved together or not at all.

A new endpoint fails `test_access.py` until its roles are listed there.

### The superadmin's authenticator code

`SUPERADMIN_MFA` in `backend/.env` decides whether the superadmin must also enter a 6-digit code. If it is
missing, the step is on.

- **Off (`false`)** works only when `APP_ENV` is `development`. Anywhere else the API and worker refuse to start
  and say why. The superadmin then signs in with the password only.
- **To turn it back on:** set `SUPERADMIN_MFA=true` or remove the line, then restart the API. The superadmin is
  asked to scan a QR code, or to enter a code if an authenticator is already set up.

The rule is one function, `needs_mfa` in `core/permissions.py`. It guards every superadmin endpoint and the
superadmin's password change. The web app only follows the `needs_mfa` answer of `/auth/me`. The database does
not check for the code.

## The worker

Every 5 seconds: sends waiting messages, processes one document. Every 15 minutes: asks Meta about message
templates that wait for approval (not in practice mode). Every minute: calendar (finishes
and releases sessions, fills assigned trainers' slots 30 days ahead), expired signups, reminders. It connects
as `repdesk_worker`, which serves all gyms but can only read and change what its jobs need. Jobs can be
repeated safely, and rows are claimed so that two workers never do the same one.

## The assistant

1. The question goes to the model with a list of fixed, read-only tools for that role.
2. A tool runs as the signed-in person, so the database refuses anything they may not see. Members' tools take
   no member id.
3. Gym documents are split into pieces of about 1,200 characters, and the five closest to the question are used.
4. No database connection is open while the model is asked, also not for the search in the documents.
5. An answer may take 45 seconds in all. The page itself gives up after 60.
6. Limits: 30 questions a person a day, 2 million tokens a gym a month, 100 document changes a gym a day.

Another provider means one new class in `ai.py`. Another embedding model also means processing all documents
again.

## Env variables (names only)

| File | Names |
|---|---|
| `backend/.env` | `APP_NAME` `APP_VERSION` `APP_ENV` `APP_TIMEZONE` `API_PORT` `CORS_ORIGINS` `SUPABASE_URL` `SUPABASE_PUBLISHABLE_KEY` `SUPABASE_SECRET_KEY` `DATABASE_URL` `WORKER_DATABASE_URL` `ENCRYPTION_KEY` `API_URL` `WEB_URL` `WHATSAPP_MODE` `AI_PROVIDER` `AI_API_KEY` `AI_CHAT_MODEL` `AI_EMBEDDING_MODEL` `SUPERADMIN_MFA` `TEST_ACCOUNT_PASSWORD` |
| `frontend/.env.local` | `NEXT_PUBLIC_APP_NAME` `NEXT_PUBLIC_APP_VERSION` `NEXT_PUBLIC_API_URL` `NEXT_PUBLIC_SUPABASE_URL` `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` |

Everything in `backend/.env` stays out of the web app. Losing `ENCRYPTION_KEY` means connecting every gym's
WhatsApp again.

## Packages added in Task 04

| Package | Why |
|---|---|
| httpx2 | Calls to Supabase, Meta and Gemini |
| pyjwt[crypto] | Checks sign-in tokens; encrypts WhatsApp secrets |
| openpyxl | Reads Excel files for import, writes the member export |
| pypdf, python-docx | Read the assistant's documents |
| python-multipart | File uploads |
| @supabase/supabase-js | Keeps the browser session and authenticator codes |
| qrcode.react | Poster and counter QR codes |
| @playwright/test | Browser tests |

## Decisions

| Date | Decision | Reason |
|---|---|---|
| 2026-12-22 | Coach schedule is `/coach/schedule`; the gym keeps `/schedule` | Both were `/schedule` in the scope, which Next.js refuses to build |
| 2026-12-22 | TypeScript 6.0.3 and ESLint 9.39.5, not the latest | Next.js 16.5.3's lint config and its plugins do not declare support for newer ones |
| 2026-12-22 | The API starts with `python -m app.main` | It runs uvicorn using `API_PORT`, so the port is set in one place |
| 2026-12-22 | Ruff, pytest and Vitest for lint and tests | Few dependencies; the home page is checked in a real browser |
| 2026-12-22 | SQLAlchemy, the Postgres driver and the Supabase client were not installed at first | Nothing used them until later tasks |
| 2026-12-22 | No CI, Docker, README or root `.env.example`, though the scope lists them | Task 01 excludes them |
| 2026-12-22 | `agentRules` and `experimental.agentUpgrade` are off in `next.config.ts` | `next dev` otherwise writes an `AGENTS.md` outside `docs/`. This also turns off Next.js upgrade reminders, including security ones |
| 2026-12-23 | The web app is in `frontend/` and the API and worker are in `backend/` | Requested in Task 02 to separate the two. This differs from the scope, which puts both under an `apps` folder |
| 2026-12-23 | Each gym has a permanent slug, made from its name, that will start its page addresses | Requested in Task 03. The web routes change in a later task |
| 2026-12-23 | The owner's assistant gets its own `/assistant` page | `/chat` is for members, and one address cannot serve both |
| 2026-12-23 | Only the owner can discount; "expiring" means 7 days before expiry | Settles two conflicts in the scope |
| 2026-12-23 | The API connects as `repdesk_api`, and the database looks up each user's role | A mistake in the API cannot open another gym's data |
| 2026-12-23 | The superadmin sees member data only through timed, logged support access | The scope says member details are not browsed otherwise. Imports need it too |
| 2026-12-23 | Undoing an import voids, cancels and archives instead of deleting | Payments can never be deleted |
| 2026-12-23 | Assigned trainers create dated sessions | One rule then prevents all double booking |
| 2026-12-23 | Database tests are in pytest, not `supabase/tests` | They connect as the real API role and need no Docker |
| 2026-12-23 | SQLAlchemy 2.1.10 and psycopg 3.3.10 added | The API now has a database connection |
| 2026-12-23 | `README.md` stays in the main folder | It is the repository's front page |
| 2026-12-23 | The assistant will use Gemini for now: `gemini-3.5-flash-lite` for chat and `gemini-embedding-2` for embeddings | Both are stable, and the chat model is low cost and supports function calling. Set in `backend/.env`, because the provider may change |
| 2026-12-23 | Signing in goes through the API, which checks limits and passes the session to the browser | Supabase alone cannot count wrong passwords per account as decided |
| 2026-12-23 | Every permission is checked twice: by the endpoint's type and by the database | A mistake in one is caught by the other |
| 2026-12-23 | Lists and totals use one database view, `member_overview` | Numbers on the dashboard always match the lists behind them |
| 2026-12-23 | Slow work (AI answers, reading files) does not hold a database connection | Supabase's pooler allows only 15 |
| 2026-12-23 | Uploaded documents keep their text, not the file | Less private data to store. The storage bucket holds logos only |
| 2026-12-24 | A session counts as conducted only when its coach marks it, after it has ended | The time passing does not prove that it took place |
| 2026-12-25 | Where training has a separate fee, a paid request and the owner's approval come before any booking. Database triggers check it | Requested in Task 06. Checking only in the API or on screen could be skipped |
| 2026-12-25 | A session is missed only when its coach marks it. Rescheduling keeps it and adds one linked session | Requested in Task 07. The history stays true, and one missed session cannot become several |
| 2026-12-25 | Sessions change only through database functions, which also write the history. The API checks working hours and days off | Requested in Task 08. Nobody can skip the other side's yes, the cut-off or the record of who did it |
| 2026-12-25 | A requested time is not reserved. Expired requests are worked out when read | An open request must not block a coach's calendar, and no job has to run on time |
| 2026-12-25 | The database refuses a new training request while a month with that coach is running, except in its last 7 days | Requested in Task 09. The fee was added again each time "Request training" was used |
| 2026-12-25 | Weekly hours can be changed only through the signed-in person's own coach profile, checked by row-level security | Requested in Task 09. It overrides the scope, where owner and staff could edit them |
| 2026-12-25 | Audit log entries older than 24 hours are deleted every hour by a job inside the database (`pg_cron`) | Requested in Task 11. It runs even when the worker or PC is off |
| 2026-12-30 | The superadmin's code can be switched off with `SUPERADMIN_MFA`, in development only | Requested in Task 17. A missing setting means on, so a server cannot lose the step by accident |
| 2026-12-30 | Owners, staff and coaches change their own name and a contact number. The number is not a login and need not be unique. The owner sees all numbers, desk staff see the coaches'. A coach's public name stays with the owner | Requested in Task 19. The same person can also be a member, who signs in with that number |
| 2026-12-30 | Members cannot change their name or phone number. Their screens show the name in the gym's member record | Requested in Task 19. A correction by the desk then shows without a second step |
| 2026-12-31 | Gym invoices are created only by hand. The database refuses the worker | Requested in Task 20: owners pay in cash, and nothing is charged automatically |
| 2026-12-31 | Whether a member can train on a day is decided by one database function, `app.day_problem`, for the booking check, the save and the clean-up | Three separate checks had disagreed, so a session could be confirmed and then disappear |
| 2026-12-31 | A freeze sends the number of sessions the person was shown, and is refused if more would be cancelled | A session booked meanwhile must not be cancelled unseen |
| 2026-12-31 | Editing a member and approving a join request send the time of the version on screen | The last save no longer overwrites someone else's change |
| 2026-12-31 | Who checked a member in "anyway", and who undid a check-in, is stored in the check-in itself | The audit log is deleted after 24 hours |
| 2026-12-31 | Nothing is stored for the analytics. New, renewed, lost and returned are worked out from memberships | Numbers always match the records, also for the time before this task |
| 2026-12-24 | `member_overview` works out all members together | One by one took over a minute with 2,000 members, now 0.2 seconds |

More decisions are in [decisions.md](decisions.md) and [progress.md](progress.md).

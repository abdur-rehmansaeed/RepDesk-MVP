# Architecture

Updated in every task. Last update: Task 03, 2026-12-23.

## Built now

| Component | Folder | What it does today |
|---|---|---|
| Web app (Next.js) | `frontend` | Home page shows the API status. One placeholder page per route. |
| API (FastAPI) | `backend/app` | `GET /health` returns status, app name and version. |
| Worker (Python) | `backend/app/worker` | Starts, logs and waits. Shares the API's code and settings. |
| Database (Supabase Postgres) | `supabase` | Full schema with Row Level Security (RLS) and demo data. See [schema.md](schema.md). |

No page or endpoint uses the database yet; only the tests do.

### Folder structure

```text
frontend/app/         pages, grouped by role
frontend/lib/         config.ts (settings), api.ts (API client)
backend/app/core/     config, db (working); auth, tenancy, permissions (empty)
backend/app/modules/  one empty package per business area
backend/app/worker/   scheduler, sender, ingestion (skeletons)
backend/tests/        unit, api, tenant_isolation
supabase/migrations/  the schema, in order
supabase/seed.sql     demo data for development
supabase/tests/       empty; database tests are in backend/tests/tenant_isolation
docs/                 all documentation; task reports in reports/
```

### Web routes

| Role | Routes |
|---|---|
| Superadmin | `/admin` |
| Owner and staff | `/dashboard` `/members` `/fees` `/schedule` `/messages` `/settings` |
| Coach | `/coach/schedule` |
| Member | `/me` `/book` `/chat` |
| Public | `/` `/join/[gymCode]` |

Role folders such as `(gym)` do not appear in the URL, so two roles cannot share a path.
No route is protected yet.

### How a request flows

1. The browser opens the home page.
2. `lib/api.ts` calls `/health` at `NEXT_PUBLIC_API_URL`.
3. The API allows browser calls only from the addresses in `CORS_ORIGINS`.
4. The page shows the result, or a plain error if the API cannot be reached.

### How a database transaction works

1. `transaction(user_id, gym_id)` in `app/core/db.py` opens a transaction as `repdesk_api`.
2. It tells the database who the user is and which gym they are in, for that transaction only.
3. The database looks up their role and applies RLS to every query.

### Env variables (names only)

| File | Names | Read in |
|---|---|---|
| `backend/.env` | `APP_NAME` `APP_VERSION` `APP_ENV` `APP_TIMEZONE` `API_PORT` `CORS_ORIGINS` `SUPABASE_URL` `SUPABASE_PUBLISHABLE_KEY` `SUPABASE_SECRET_KEY` `DATABASE_URL` | `app/core/config.py` |
| `frontend/.env.local` | `NEXT_PUBLIC_APP_NAME` `NEXT_PUBLIC_APP_VERSION` `NEXT_PUBLIC_API_URL` `NEXT_PUBLIC_SUPABASE_URL` `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | `lib/config.ts` |

`SUPABASE_SECRET_KEY` and `DATABASE_URL` belong to the API only and must never reach the web app.

## Planned (from the scope, not built)

- **Supabase:** Auth, Storage and vector search. The `vector` extension is on, but nothing uses it yet.
- **Gym addresses:** each gym page will start with the gym slug, such as `/iron-house/dashboard`.
- **Owner assistant:** its own `/assistant` page, separate from the member `/chat`.
- **Signed-in requests:** the user signs in with Supabase Auth, and the web app sends the token to
  the API. The API verifies it, finds the gym and role, checks permission, and runs the query as a
  restricted database role so RLS enforces the same limits.
- **Worker:** schedules reminders, sends queued WhatsApp messages from a Postgres outbox, and
  processes documents.
- **WhatsApp Cloud API:** one sender number per gym.
- **Assistant:** a swappable AI provider, used only through the API.

## Decisions

| Date | Decision | Reason |
|---|---|---|
| 2026-12-22 | Coach schedule is `/coach/schedule`; the gym keeps `/schedule` | Both were `/schedule` in the scope, which Next.js refuses to build |
| 2026-12-22 | TypeScript 6.0.3 and ESLint 9.39.5, not the latest | Next.js 16.5.3's lint config and its plugins do not declare support for newer ones |
| 2026-12-22 | The API starts with `python -m app.main` | It runs uvicorn using `API_PORT`, so the port is set in one place |
| 2026-12-22 | Ruff, pytest and Vitest for lint and tests | Few dependencies; the home page is checked in a real browser |
| 2026-12-22 | SQLAlchemy, the Postgres driver and the Supabase client are not installed yet | Nothing uses them until later tasks |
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

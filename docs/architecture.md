# Architecture

Updated in every task. Last update: Task 02, 2026-12-23.

## Built now

| Component | Folder | What it does today |
|---|---|---|
| Web app (Next.js) | `frontend` | Home page shows the API status. One placeholder page per route. |
| API (FastAPI) | `backend/app` | `GET /health` returns status, app name and version. |
| Worker (Python) | `backend/app/worker` | Starts, logs and waits. Shares the API's code and settings. |

Nothing connects to Supabase yet.

### Folder structure

```text
frontend/app/         pages, grouped by role
frontend/lib/         config.ts (settings), api.ts (API client)
backend/app/core/     config (working); auth, tenancy, permissions (empty)
backend/app/modules/  one empty package per business area
backend/app/worker/   scheduler, sender, ingestion (skeletons)
backend/tests/        unit, api, tenant_isolation
supabase/             migrations and tests (empty)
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

### Env variables (names only)

| File | Names | Read in |
|---|---|---|
| `backend/.env` | `APP_NAME` `APP_VERSION` `APP_ENV` `APP_TIMEZONE` `API_PORT` `CORS_ORIGINS` `SUPABASE_URL` `SUPABASE_PUBLISHABLE_KEY` `SUPABASE_SECRET_KEY` `DATABASE_URL` | `app/core/config.py` |
| `frontend/.env.local` | `NEXT_PUBLIC_APP_NAME` `NEXT_PUBLIC_APP_VERSION` `NEXT_PUBLIC_API_URL` `NEXT_PUBLIC_SUPABASE_URL` `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | `lib/config.ts` |

`SUPABASE_SECRET_KEY` and `DATABASE_URL` belong to the API only and must never reach the web app.

## Planned (from the scope, not built)

- **Supabase:** Postgres with Row Level Security (RLS), Auth, Storage and pgvector. The schema is a later task.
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

# Setup (Windows, PowerShell)

Needs Node 24 with npm, and Python 3.11. Run each block from the main folder.

## 1. Env files

Skip this if the real files already exist: the command would replace them.

```powershell
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env.local
```

Every app starts with the Supabase values blank. To fill them in, open the project in the
[Supabase dashboard](https://supabase.com/dashboard):

| Value | Where to find it | Goes in |
|---|---|---|
| Project URL | **Integrations > Data API**, or the **Connect** button | `SUPABASE_URL` (API), `NEXT_PUBLIC_SUPABASE_URL` (web) |
| Publishable key (`sb_publishable_...`) | **Settings > API Keys** | `SUPABASE_PUBLISHABLE_KEY` (API), `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (web) |
| Secret key (`sb_secret_...`) | **Settings > API Keys** | `SUPABASE_SECRET_KEY` (API only) |
| Database connection string | **Connect > Session pooler**, then see section 3 | `DATABASE_URL` (API only) |

- Never put the secret key or `DATABASE_URL` in `frontend`. Anything named `NEXT_PUBLIC_` is visible in the browser.
- Use the publishable and secret keys, not the older `anon` and `service_role` keys.
- Use the Session pooler address. The direct one works only on networks with IPv6.

## 2. Install

API and worker:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

Web:

```powershell
cd frontend
npm ci
```

## 3. Database

Sign in to the Supabase CLI and link the project once. The project ref is the first part of the project URL.

```powershell
npx supabase@3.7.0 login
```

```powershell
npx supabase@3.7.0 link <project-ref>
```

See which migrations would be applied, then apply them:

```powershell
npx supabase@3.7.0 db push --remote --dry-run
```

```powershell
npx supabase@3.7.0 db push --remote
```

On the development project, add `--include-seed` to both for the demo data. Never use it on production.

On a new project, set the API role's password after the first push. In the dashboard's **SQL Editor**, run
this with a long password of letters and numbers only, and do not save the query:

```sql
alter role repdesk_api with password 'YOUR-NEW-PASSWORD';
```

Then set `DATABASE_URL` in `backend/.env` to the Session pooler address with two parts changed: the user
is `repdesk_api.<project-ref>` instead of `postgres.<project-ref>`, and the password is the one you just set.

## 4. Run

Use one terminal for each. Press Ctrl+C to stop.

API, at http://localhost:8000/health:

```powershell
cd backend
.\.venv\Scripts\python -m app.main
```

Worker (starts, logs and waits; it does no work yet):

```powershell
cd backend
.\.venv\Scripts\python -m app.worker
```

Web, at http://localhost:3000:

```powershell
cd frontend
npm run dev
```

Restart an app after changing its env file.

## 5. Tests and lint

The tenant isolation tests need `DATABASE_URL` and the demo data. They roll back everything they change,
and are skipped while `DATABASE_URL` is blank.

API:

```powershell
cd backend
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m ruff check .
```

Web:

```powershell
cd frontend
npm test
npm run lint
```

## Changing a port

| Port | Change it in | Then update |
|---|---|---|
| API (8000) | `API_PORT` in `backend/.env` | `NEXT_PUBLIC_API_URL` in `frontend/.env.local` |
| Web (3000) | `-p 3000` in the `dev` and `start` scripts in `frontend/package.json` | `CORS_ORIGINS` in `backend/.env` |

Next.js cannot read its port from an env file.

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
| Database connection string | **Connect**, then put your database password in it | `DATABASE_URL` (API only) |

- Never put the secret key or `DATABASE_URL` in `frontend`. Anything named `NEXT_PUBLIC_` is visible in the browser.
- Use the publishable and secret keys, not the older `anon` and `service_role` keys.
- `DATABASE_URL` can stay blank until the schema task, which decides the connection type and database role.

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

## 3. Run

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

## 4. Tests and lint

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

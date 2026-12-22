# Task 01: Scaffolding report

## 1. Summary

The web app, API and worker are in place and start with the Supabase keys blank. The home page
shows the live API status, or a plain error when the API is down. All six "Done when" items pass.
Nothing connects to Supabase yet, and nothing was committed.

## 2. What was built

- **API:** FastAPI with `GET /health`, settings read in one file, and CORS limited to the web address.
- **Worker:** scheduler, sender and ingestion skeletons that log and wait.
- **Web:** Next.js home page, a small API client, and 12 placeholder pages across the roles.
- **Structure only:** auth, tenancy, permissions and the 10 business modules.
- **Tests and lint:** pytest and Ruff for the API; Vitest and ESLint for the web app.
- **Docs:** setup guide and architecture.

## 3. Files created or changed

- **Main folder:** `CLAUDE.md`, `.gitignore`. `Docs` was renamed to `docs`; its two files are unchanged.
- **`apps/api/`:** `requirements.txt`, `pyproject.toml`, `.env.example`, `.env`, `app/main.py`,
  `app/core/` (config, auth, tenancy, permissions), `app/modules/` (10 packages),
  `app/worker/` (`__main__`, scheduler, sender, ingestion), `tests/api/test_health.py`
- **`apps/web/`:** `package.json`, `package-lock.json`, `tsconfig.json`, `next.config.ts`,
  `postcss.config.mjs`, `eslint.config.mjs`, `.env.example`, `.env.local`, `lib/` (config, api,
  api.test), `app/` (layout, styles, home page, 12 placeholder pages)
- **`docs/`:** `setup.md`, `architecture.md`, `reports/01-scaffolding.md`
- **Empty folders:** `supabase/migrations`, `supabase/tests`, `apps/api/tests/unit`,
  `apps/api/tests/tenant_isolation`

## 4. Commands to run

Dependencies are already installed. Run each block from the main folder, in its own terminal.

API:

```powershell
cd apps/api
.\.venv\Scripts\python -m app.main
```

Worker:

```powershell
cd apps/api
.\.venv\Scripts\python -m app.worker
```

Web, then open http://localhost:3000:

```powershell
cd apps/web
npm run dev
```

Install, test and lint commands are in `docs/setup.md`.

## 5. Verification results

| # | Done when | Result | Evidence |
|---|---|---|---|
| 1 | Fresh install works from `setup.md` | Pass | In a clean copy with no env files or packages, the env, install, test and lint steps all succeeded. The run steps were checked in the project folder. |
| 2 | API on 8000, `/health` responds | Pass | HTTP 200: `{"status":"ok","name":"RepDesk","version":"0.1.0"}` |
| 3 | Web on 3000 shows the API status | Pass | In a browser: "API status: ok (RepDesk 0.1.0)". With the API off: "Cannot reach the API at http://localhost:8000. Is it running?" |
| 4 | Worker starts without errors | Pass | All three parts logged "ready", and it was still running after 6 seconds. Stopping it with Ctrl+C was not tested. |
| 5 | Tests and lint pass | Pass | API: 1 test, Ruff clean. Web: 2 tests, ESLint clean. |
| 6 | No secret in any file Git would track | Pass | In a temporary Git copy, fake secrets placed in `apps/api/.env` did not appear in any tracked file. The real key fields are blank. |

Also checked: the production build passes, all 12 placeholder pages return 200, and CORS gives no
access to another address.

## 6. Decisions made

Approved in Phase 1:
- The coach schedule is at `/coach/schedule`; the gym keeps `/schedule`.
- Build in `RepDesk-MVP`, with `docs` in lowercase.
- Ruff, pytest and Vitest; the database packages wait until a task needs them.
- TypeScript 6.0.3 and ESLint 9.39.5 instead of the latest versions.

Made while building:
- **Agent files switched off:** Next.js writes an `AGENTS.md` into `apps/web` each time the dev
  server starts. Two settings in `next.config.ts` stop that. One of them also turns off Next.js
  upgrade reminders, including security ones.
- **Supabase URL:** filled in the two real env files, and left blank in the examples.
- **Python packages:** `requirements.txt` pins the packages we use directly, not the ones they pull in.

## 7. Issues and risks

- **ESLint 9 is no longer supported.** npm shows this warning on install, and I did not know it when
  I proposed the version. It affects linting only. Three plugins used by Next's config do not
  declare support for ESLint 10.
- **No security reminders from Next.js,** because of the setting above. `npm audit` reported 0 known
  vulnerabilities today.
- **No page is protected.** Every placeholder page is open until sign-in is built.
- **Empty folders are not kept by Git.** They will be missing from a clone until they contain a file.
- **Supabase's older keys are being retired.** Its docs give both late 2026 and early 2027. This
  project uses the new key names.

## 8. What I need to do

1. Fill in the Supabase keys when a task needs them. `docs/setup.md` says where to find each one.
   Do not paste them in chat.
2. Leave `DATABASE_URL` blank until Task 02.
3. Answer the open questions below.

## 9. Suggestions (not implemented)

- Try ESLint 10. Next's own new-project template already uses it, despite the plugin limits.
- Run `npm audit` regularly, since the Next.js reminders are off.
- Add a `.gitkeep` file to each empty folder when you start using Git.

## 10. Open questions

Before Task 02:
1. Have phone + password sign-in and RLS from FastAPI been proven (Stage 0)? Both affect the schema.

For later tasks:
2. Can staff give a discount when approving a signup? F4 says both yes and owner only.
3. Does "expiring" mean the reminder window (F3) or 7 days (F9)?
4. Where should the owner's assistant live? `/chat` is listed only for members.

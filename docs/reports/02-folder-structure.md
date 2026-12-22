# Task 02: Folder structure report

## 1. Summary

The web app is now in `frontend/`, and the API and worker are in `backend/`. The old `apps` folder is
gone. Your env files moved unopened and are unchanged. All five "Done when" items pass. No
application code was edited, and nothing was committed.

## 2. What was built

Nothing new; this was a move.

- The `api` folder became `backend/`, and the `web` folder became `frontend/`.
- The Python `.venv` was recreated in `backend/` from `requirements.txt`, with the same package
  versions as before.
- Old build output and caches were deleted, since they can hold old paths.

## 3. Files created or changed

- **Moved, contents unchanged:** every file in the two app folders, including the four env files.
- **Changed:** `docs/setup.md` and `docs/architecture.md` (paths, the new decision, and the outdated
  "Task 02" schema wording).
- **Created:** `docs/reports/02-folder-structure.md`
- **Removed:** the empty `apps` folder.
- **No change needed:** `.gitignore`, app code and app config.

## 4. Commands to run

Dependencies are already installed. Run each block from the main folder, in its own terminal.

API:

```powershell
cd backend
.\.venv\Scripts\python -m app.main
```

Worker:

```powershell
cd backend
.\.venv\Scripts\python -m app.worker
```

Web, then open http://localhost:3000:

```powershell
cd frontend
npm run dev
```

Install, test and lint commands are in `docs/setup.md`.

## 5. Verification results

| # | Done when | Result | Evidence |
|---|---|---|---|
| 1 | The `apps` folder no longer exists | Pass | It was empty after the moves, then removed. |
| 2 | API responds and the web page shows "ok" | Pass | `/health` returned HTTP 200. In a browser: "API status: ok (RepDesk 0.1.0)". |
| 3 | Worker starts | Pass | All three parts logged "ready", and it was still running after 6 seconds. |
| 4 | Tests, lint and production build pass | Pass | Backend: 1 test, Ruff clean. Frontend: 2 tests, ESLint clean, build succeeded. |
| 5 | No old paths left | Pass | A search found them only in `01-scaffolding.md`, which is unchanged. The scope PDF was not searched or changed. |

Env files:

- **Unchanged:** file hashes matched before and after the move for all four.
- **Set in `backend/.env`:** `APP_NAME`, `APP_VERSION`, `APP_ENV`, `APP_TIMEZONE`, `API_PORT`,
  `CORS_ORIGINS`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `DATABASE_URL`
- **Blank in `frontend/.env.local`:** only `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`
- **Ignored by Git:** tested in a temporary repository with dummy env files, because the project is not
  a Git repository yet. Both real env paths are ignored.
- **No leaks:** the secret key and `DATABASE_URL` values were not found in any other project file or in
  the web build. One dev server lock file could not be read.

## 6. Decisions made

- Use `frontend/` and `backend/` instead of the scope's `apps` layout, as you asked. This is recorded
  in `docs/architecture.md`.
- Change "Task 02" to "the schema task" in the two docs, as you approved.

## 7. Issues and risks

- **Old shortcuts:** editor settings or terminals that point to the old folders need updating.
- **The scope PDF still shows the old layout.** `docs/architecture.md` is the current reference.
- **Credentials not tested.** They are set, but nothing connects to Supabase yet, so this does not show
  that they work.
- Risks from Task 01 still apply, including unsupported ESLint 9 and pages without sign-in.

## 8. What I need to do

1. Reopen any editor or terminal that was using the old folders.
2. Fill in `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` in `frontend/.env.local` before sign-in is built. It
   is the same publishable key as in `backend/.env`. Never put the secret key there.

## 9. Suggestions (not implemented)

- Start using Git before the schema task, so later changes can be reviewed and undone.

## 10. Open questions

Still open from Task 01:

1. Have phone + password sign-in and RLS from FastAPI been proven (Stage 0)? Both affect the schema.
2. Can staff give a discount when approving a signup? F4 says both yes and owner only.
3. Does "expiring" mean the reminder window (F3) or 7 days (F9)?
4. Where should the owner's assistant live? `/chat` is listed only for members.

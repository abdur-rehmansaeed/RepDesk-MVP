# Task 16: Remove old and unnecessary files, final report

26 Dec 2026. Nothing is committed.

## 1. Summary

Everything approved is deleted and all checks pass, including all 20 browser tests. The front end had no unused code
files, so no app code was removed.

| Deleted | Files | Size | Can Git restore it? |
|---|---|---|---|
| `docs/reports/13-screens/` and `15-screens/` | 290 | 28.6 MB | No, they were never committed |
| The 27 written reports in `docs/reports/` | 27 | About 0.1 MB | Yes |
| `frontend/screens/` | 2 | 17 KB | Yes |
| `frontend/.next/` | 1,535 | 504.9 MB | No, but the build makes it again |
| `frontend/tsconfig.tsbuildinfo`, `frontend/node_modules/.cache/` | 3 | 0.2 MB | No, made again |
| 20 `__pycache__` folders, `.pytest_cache`, `.ruff_cache` in `backend` | – | 1.1 MB | No, made again |
| The temporary folder outside the project | 1,075 | 379.5 MB | No |

## 2. Root cause

Not a bug.

## 3. Files created or changed

- `docs/progress.md`: 14 links to old reports removed.
- `docs/architecture.md`: the picture script removed, and reports are "from Task 16 on".
- `docs/reports/16-remove-old-files.md`: this report.
- `docs/CLAUDE.md` is unchanged: it names only the folder for future reports, which still exists.

## 4. Database changes and migrations

None by the clean-up. The browser tests added a few made-up members, bookings, payments and one gym to the Test gyms.

## 5. Tests

| Check, after deleting | Result |
|---|---|
| Production build, from an empty `.next` | Passed |
| Types | Passed |
| Lint | Passed |
| Unit tests | 6 of 6 passed |
| Browser tests, on the production build | 20 of 20 passed, none skipped (5.6 minutes) |

Not run: back-end tests, because no back-end code changed, and the browser tests on the development server.

## 6. How to test

Start the web app and sign in as each role (owner, staff, coach, member, superadmin). Every screen should look and work
as before. Open `docs/progress.md`: no link should point to a missing file.

## 7. Not done, issues and risks

- `task-14-plan.md` was kept at first, then deleted at the user's request. The temporary folder is now empty.
- The pictures are gone for good. The picture script can come back from Git.
- `frontend/.next` exists again, because the build made it. The development cache returns with `npm.cmd run dev`.

## 8. What you need to do next

1. Start the web app: `cd D:\RepDesk-MVP\frontend`, then `npm.cmd run dev`. The API and worker need no restart.
2. Commit when you are happy.

## 9. Suggestions (not implemented)

None.

## 10. Open questions

None.

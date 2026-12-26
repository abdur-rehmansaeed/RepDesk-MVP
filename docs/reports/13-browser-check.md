# Task 13: browser tests and screenshots before the redesign

## Summary

- Lint, unit tests and the production build pass. Of the 20 browser tests, 19 passed and 1 failed. It passed when run again alone.
- **The failure is a real risk:** the assistant told a member the wrong price, Rs 632 instead of Rs 623.
- All 70 approved screens are photographed in both sizes: 140 files. No page is wider than the screen.
- Nothing in the app, the existing tests or the database structure changed. Nothing was fixed.

## Test results

| Check | Result |
|---|---|
| `npm run lint` | Passed |
| `npm test` | 6 passed |
| `npm run build` | Passed |
| Browser tests, all 20 once, three at a time | 19 passed, 1 failed (6.7 minutes) |
| The failed test, run again alone | Passed (45 seconds) |

The browser tests ran in Playwright's own Chromium, with the project's other settings. Plain `npx playwright test` cannot
start on this PC, because it needs Microsoft Edge.

**The failure:** `assistant.spec.ts`, "owner adds information, and a member gets it from the assistant".

- **Cause: passes only sometimes, because the AI model made a mistake.** It is not an outdated test or a test data problem.
- **Evidence:** the saved text said "Renting a boxing glove pair costs Rs 623 a day." It was the gym's only text. The saved
  answer said "Boxing gloves ka rent Rs 632 per day hai." The model swapped two digits.
- A real member could be told a wrong price in the same way. I do not know how often it happens.

## Screenshots

All files are in `docs/reports/13-screens/`. Each name below has a `-phone.png` and a `-computer.png` file.

| Role | Page | Files |
|---|---|---|
| Signed out | `/login`, `/join/<code>` | `signed-out-login`, `signed-out-join` |
| Owner | Dashboard | `owner-dashboard` |
| Owner | Members | `owner-members`, `owner-member`, `owner-signups`, `owner-poster`, `owner-import-empty`, `owner-import-finished` |
| Owner | Fees | `owner-fees-cash`, `owner-fees-owing`, `owner-receipt` |
| Owner | Schedule | `owner-schedule-` + `calendar`, `bookings`, `requests`, `trainers`, `hours` |
| Owner | Messages | `owner-messages-` + `all`, `waiting`, `failed`, `reminders` |
| Owner | Assistant | `owner-assistant-ask`, `owner-assistant-information` |
| Owner | Settings | `owner-settings-` + `plans`, `team`, `rules`, `profile`, `activity` |
| Owner | `/change-password`, `/admin/gyms` | `owner-change-password`, `owner-refused` |
| Owner | Dialogs you asked for | `owner-dialog-` + `renew`, `take-payment`, `freeze`, `add-fee`, `book-training`, `reschedule`, `cancel` |
| Owner | Extra dialogs | `owner-dialog-` + `new-member`, `edit-details`, `approve-signup`, `new-plan`, `add-person`, `new-reminder`, `add-information`, `assign-trainer` |
| Staff | Where it differs from the owner | `staff-dashboard`, `staff-member`, `staff-fees-cash`, `staff-schedule-requests`, `staff-dialog-renew` |
| Coach | `/<gym>/coach/schedule` | `coach-sessions`, `coach-clients`, `coach-hours`, `coach-dialog-book-training`, `coach-dialog-time-off` |
| Member | `me`, receipt, `book`, `chat` | `member-membership`, `member-receipt`, `member-book`, `member-assistant`, `member-dialog-reschedule`, `member-dialog-cancel` |
| Superadmin | `/login/code`, gyms, analytics | `superadmin-login-code`, `superadmin-gyms`, `superadmin-analytics`, `superadmin-dialog-new-gym` |
| Superadmin | One gym | `superadmin-gym-` + `overview`, `billing`, `members`, `import`, `whatsapp` |

**Not photographed:** the authenticator setup page (QR code and key), every dialog with a temporary password, and `/` and
`/admin`, which only send people on. The webhook verify token is covered in both WhatsApp pictures.

## Problems seen on the screens

**Cut off or overlapping**

1. **Coach, My hours, phone:** the times do not fit their boxes: "09:00:0".
2. **Week calendar, computer:** the "Choose a new time" button is wider than its day and runs into the next one
   (`owner-dialog-reschedule-computer`).
3. **Book training, phone:** the coach's approved dates are cut off: "25 Dec 2026 to 24 Jan 2".
4. **Tabs, phone:** Schedule, Settings and the superadmin's gym page have more tabs than fit. They scroll sideways, but the
   last ones are hidden or cut.

**Layout**

5. **Gym information, computer:** "Upload a file" floats in the middle of the header instead of beside "Add text".
6. **Week calendar, computer:** days are so narrow that every time breaks over two lines.
7. **Plain buttons** such as Edit, Archive and Use again start further right than the text above them.
8. **Settings, Plans:** archived plans are mixed in with the active ones, so the list gets long.

**Wording**

9. Daily cash says "1 receipts".
10. Activity says "Reschedule accept" beside "Reschedule requested".
11. A member's dialog is titled "Reschedule Test Coach", as if the coach were being moved.
12. Messages says "22 charged by Meta" in practice mode, where nothing is sent.
13. The WhatsApp steps go 1, 3, 4 once a number is connected, because step 2 is then hidden.
14. Some labels are in small letters ("approved", "owner"), others are not ("Active", "Paid").

## Files created

- `frontend/screens/screens.ts` and `frontend/screens/screens.config.ts`: the screenshot script and its settings.
- `docs/reports/13-screens/`: 140 pictures, 14 MB.
- `docs/reports/13-browser-check.md`: this report.

Outside the project, Playwright's own Chromium is now installed on this PC. `package.json` did not change.

## Commands to run

In `D:\RepDesk-MVP\frontend`, with the API, worker and web app running:

```powershell
$env:SCREENS = "14-screens"
npx playwright test -c screens/screens.config.ts
```

This takes about 4 minutes and saves to `docs/reports/14-screens`. Use a new name for each step. Without the first line it
**overwrites** the pictures from this task.

## Issues and risks

- **The script needs data the browser tests make:** an approved training month for Test Member, a member who owes money and
  a "Test Gym ...". Test Member's month ends on 24 January 2027. Running the browser tests renews it.
- **Some differences will not come from the redesign:** dates, names and list lengths change with every test run.
- **Limits of the pictures:** on phone, the bottom menu covers a strip of long pages. Lists that scroll inside a box show
  only their first part. A button that was just clicked can still have a slight tint.
- **I took the pictures twice.** The first set missed the gym's logo and showed mouse-over colours, so I corrected my script.
- **Test data made:**
  - The browser tests added 4 members to Test Browser, one new "Test Gym ...", and their payments and sessions.
  - The two screenshot runs booked and cancelled one session each for Test Member.
  - The assistant got two paid questions.
- WhatsApp stayed in practice mode. The superadmin's temporary authenticator is removed.
- The API, worker and web app are still running.

## What I need to do

1. Look through the pictures.
2. Answer the open questions below.
3. Commit the new files if you want to keep them. I made no commits.

## Suggested fixes (not made)

1. **Wrong price from the assistant:** set the model's randomness from 0.2 to 0, and check that every number in an answer
   appears in the gym's information or data. The first is one line but may not be enough. The check is safer.
2. **Browser tests without Edge:** remove `channel: "msedge"` from `playwright.config.ts`.
3. **Screen problems 1 to 8:** fix them as part of the redesign.
4. **Wording, 9 to 14:** small text changes, in the redesign or before it.

## Open questions

1. Should I fix the assistant's wrong prices before the redesign? I suggest yes, as its own small task.
2. May I remove the Edge setting, so `npx playwright test` works on this PC? I suggest yes.
3. Should the wording fixes be part of the redesign? I suggest yes, in the step that changes each screen.

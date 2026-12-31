# Task 20, Part A: fixes for the edge case findings, final report

31 December 2026, branch `staging`. Nothing is committed. Part B is not started.

## 1. Summary

Asked: fix findings 1 to 40 of report 18 with your decisions, stop automatic invoices first, then report and wait.

Done: 39 findings are fixed. Number 34, the 15 minute lock, stays as it is, as you decided. Gym invoices are now created
by hand only. Three migrations are applied, and they delete no data.

**Do this today:** the January invoices no longer appear by themselves. Create one for each gym: Superadmin > the gym >
Billing > create invoice.

### Each finding

| No. | Result | What happens now |
|---|---|---|
| 1 | Fixed | No database connection is held while the assistant waits for the AI |
| 2 | Fixed | A day inside a planned freeze is refused: "The membership is frozen on this day." |
| 3 | Fixed | The archive box names the debt, the end date and the booked sessions. Today shows "Owed by archived members" apart from "Still owed", and Members has the filter "Archived and still owing" |
| 4 | Fixed | The second person to end a freeze reads "This freeze is already over." The days come off once |
| 5 | Fixed | Cancelling a membership also ends the effect of its freeze |
| 6 | Fixed | An owner or staff member who coaches can finish their own sessions and answer requests |
| 7 | Fixed | A reminder time after sending stops is refused. An earlier stop time is refused too while a later reminder exists |
| 8 | Fixed | "Send again" shows only on the day the message was written, and never for someone who stopped messages |
| 9 | Fixed | A newer join request with the same name and number replaces the waiting one. If the desk had the old one open, it must look again |
| 10 | Fixed | Switching off "Working now" says how many members and coming sessions there are. Schedule lists them with "Move". Staff can move them only when the old coach is not working; the owner always can |
| 11 | Fixed | The same fee sent twice is added once |
| 12 | Fixed | A temporary password stays until the box is closed. A box cannot be closed while it saves |
| 13 | Fixed | Hours that touch count as one block. Hours past midnight are still not possible, as agreed |
| 14 | Fixed | The box for turning off access says that a coach stays bookable, and can stop the bookings as well |
| 15 | Fixed | There is a Log out button on the error screen |
| 16 | Fixed | Search waits until typing stops |
| 17 | Fixed | Impossible values get "One of these values is not valid", not an error 500 |
| 18 | Fixed | Urdu digits in phone numbers are converted |
| 19 | Fixed | Join dates before 1950 or more than a year ahead are refused |
| 20 | Fixed | "This link does not work. Please ask at the desk." |
| 21 | Fixed | Long words break, so the page does not scroll sideways (320 px tested) |
| 22 | Fixed | The assistant stops after about 45 seconds with a message |
| 23 | Fixed | Today and Fees move to the new day at midnight, Pakistan time |
| 24 | Fixed | The poster uses the public address (`WEB_URL`). While that is `localhost`, it says "Do not print these yet" |
| 25 | Fixed | A new chat is still empty after a reload |
| 26 | Fixed | "Active members" is active, expiring and frozen on both screens |
| 27 | Fixed | The desk chooses another plan when the requested one is archived |
| 28 | Fixed | Failed test messages are left out of the failed count |
| 29 | Fixed | "Correct email" for the owner, a reactivation invoice is due in 7 days, and a reopened invoice keeps its note |
| 30 | Fixed | Of two people who assign a slot to one member together, the second is refused |
| 31 | Fixed | Members can withdraw an unpaid request, and its fee is voided. One open request for each coach |
| 32 | Fixed | A refused undo names the members in the way. Rows with errors still need a new file, as agreed |
| 33 | Fixed | A repeated save says "already saved the first time" and to reset the password to see one |
| 34 | Not changed | Your decision |
| 35 | Fixed | The member export is a real Excel file, with phone numbers as text |
| 36 | Fixed | The second person to save a member is told that someone changed it. Ticking consent after a STOP shows a warning |
| 37 | Fixed | "stop", "please stop", "stop messages" and "unsubscribe" stop messages |
| 38 | Fixed | Days between two memberships cannot be booked |
| 39 | Fixed | The freeze box says how many sessions will be cancelled, and that no replacement is owed |
| 40 | Fixed, tested only with a fake Meta | The worker asks Meta about waiting templates every 15 minutes |

## 2. Root cause

1. A later step did not look again at something that had changed: 2, 4, 5, 8, 9, 30, 36 and 38.
2. Boxes did not say what else would happen: 3, 10, 14, 33 and 39.
3. A reload that failed replaced the page: 12. An answer that got lost led to a second fee: 11.
4. The assistant asked the AI while it held a database connection: 1.
5. The other findings are separate small gaps.

## 3. Files created or changed

The folder also holds the uncommitted Tasks 17, 18 and 19. Some files below have changes from both.

- **Created:** migrations 0034, 0035 and 0036; `backend/tests/api/test_freezes.py`;
  `frontend/components/schedule/left.tsx`; `frontend/e2e/weak-spots.spec.ts`; `frontend/lib/api.test.ts`; this report.
- **Backend, `app/core`:** `auth.py`, `errors.py`, `permissions.py`, `values.py`.
- **Backend, `app/modules`:** `assistant` (ai, router, tools), `booking/router.py`, `coaches/router.py`, `fees` (router,
  service), `gyms` (admin, router, staff), `members` (router, service), `reports/router.py`, `signup/router.py`,
  `training/router.py`, `whatsapp` (admin, meta, router, webhook).
- **Backend, `app/worker`:** `__main__.py`, `scheduler.py`, `sender.py`.
- **Frontend pages:** Today, Fees, Members, one member, sign-ups, poster, Messages, Schedule.
- **Frontend components:** `account`, `ui`, `admin` (billing, import, members, overview), `assistant/chat`, `members`
  (dialogs, new), `schedule` (booking, calendar, changes, member-picker, requests), `settings/team`.
- **Frontend `lib`:** `api.ts`, `hooks.ts`, `types.ts`.
- **Tests:** the API tests of each area, `tenant_isolation/test_rules.py`, and the schedule, superadmin and assistant
  browser tests.
- **Docs:** `architecture.md`, `decisions.md`, `guides.md`, `progress.md`, `schema.md`, `setup.md`.

## 4. Database changes and migrations applied

All three are applied to Supabase. They delete no rows.

| Migration | What it does |
|---|---|
| `0034_invoices_by_hand` | The worker may no longer read or add gym invoices |
| `0035_freezes_and_coaching` | Rules for frozen days and days without a membership, touching hours, owners and staff who coach, moving a coach's members, withdrawing a request (new status "withdrawn") |
| `0036_messages_and_members` | Newer join requests, "Send again", test messages in the count, the owner's email, undoing an import, the worker saving Meta's decision |

0037 was approved but not needed. The numbers differ from my plan, because the invoice change came first.

## 5. Tests

| Tests | Passed | Failed | Skipped |
|---|---|---|---|
| Backend | 325 | 1 | 0 |
| Assistant, 50 questions to the real AI | 1 (47 of 50 answers right, 45 needed, no data leaked) | 0 | 0 |
| Browser (Edge, phone width) | 41 | 0 | 0 |
| Frontend units | 9 | 0 | 0 |
| ruff, tsc, eslint, production build | all clean | | |

- **The one failure is an old one:** `test_demo_data_covers_every_gym_table` expects activity entries that the app deletes
  after 24 hours. It is not from this task.
- **Not one clean run:** I ran the backend tests in parts side by side. Ten more failed at first. Three clashed over the
  same demo login or coach, and seven were tests that expected the old behaviour or were missing data. All ten pass now, run again
  after the fix. I did not repeat the whole suite after that; only test files had changed.
- **Edge, not Chromium:** Playwright's own browser is not installed on this PC.
- I also looked at pictures of the changed screens at 375 and 1280 px. Some used made-up answers, for example a coach
  who left.

Not tested:

- WhatsApp with a real Meta account (37 and 40 above all).
- A real phone, Safari, Firefox, and the Excel file opened in Excel itself.
- "Send again" for a message from an earlier day has no automated test, because nobody may write old messages. The rule
  itself is in the database.
- A real midnight. 23 was tested with a made-up clock.

## 6. How to test

Restart first (section 8). Use a test gym.

**Owner**
1. Freeze a member who has booked sessions. The box must say how many are cancelled. (39)
2. Freeze a member from next week, then try to book a day inside it. It must be refused. (2)
3. Archive a member who owes money. Compare "Still owed" and "Owed by archived members" on Today. (3)
4. Settings > Staff and coaches > Edit a coach, switch off "Working now", save. Then Schedule > Move. (10)
5. Messages > Reminders: choose a time after sending stops. It must be refused. (7)
6. Members > More > Download members (Excel), and open the file. Phone numbers must start with 0 or +92. (35)
7. Tonight: leave Today open past midnight. The date must change by itself. (23)

**Desk staff**
1. Reset a member's password, then switch off the internet. The password must stay on screen. (12)
2. Open one member in two browsers, change the name in both and save both. The second must be told. (36)
3. Send the join form twice with different plans. Only the newer request may wait. (9)

**Coach**
1. Save 9:00 to 12:00 and 12:00 to 15:00, then book one hour at 11:30. It must work. (13)

**Member**
1. Ask for a coach, then withdraw the request. Its fee must be gone. (31)
2. Assistant > New chat, then reload. It must stay empty. (25)

**Superadmin**
1. Create a January invoice by hand. After that, January must no longer be offered.
2. Correct a test owner's email and sign in with the new one and the old password. (29)

## 7. Not done, issues and risks

- **Forgotten invoices:** nothing reminds you to create the monthly invoices.
- **`WEB_URL` is still `localhost`,** so posters must not be printed yet.
- **Old app code:** until you restart the API, the old code runs against the new database. For example, approving a join
  request needs both new parts.
- The browser tests left more "Test ..." records, among them one test gym.
- My worker ran for about 8 minutes in practice mode. It cancelled 4 old waiting messages, as it always does after their
  day has passed. Nothing was really sent.
- **One odd assistant answer:** to "How many members are active?" the AI once wrote only "_not_of_interest". That text is
  not in our code; the AI made it up. The owner would see it as the answer.
- Google's AI is sometimes busy and answers with an error. The app then says "Please try again in a minute."

## 8. What you need to do next

1. Restart the API, the worker and the web app. My own copies are stopped.
2. Create the January invoices by hand.
3. Do the checks in section 6, at least owner 1 to 4 and superadmin 1.
4. Commit when you are happy. It includes Tasks 17, 18 and 19.
5. Say "go" for Part B.

## 9. Suggestions, not implemented

1. Show the superadmin which gyms have no invoice yet for this month.
2. Repair the old failing test, so that a red result always means something.
3. Give the tests their own Supabase project. They are slow, clash with each other, and fill your database with test records.

## 10. Open questions

1. **Test gyms.** There are more than 34 active gyms, most of them made by tests. Example: "Test Gym 1798..." counts in the
   superadmin's totals next to your real gyms. Should I list them so that you can choose which to suspend? I would delete
   nothing.

# Decisions

The user's answers for Task 04. Where these differ from the scope, these win.

## Order of authority

1. The user's changes when starting the build
2. The Phase 1 answers
3. The "Decisions already made" in the Task 04 prompt
4. The scope PDF

## The user's changes when starting

- **No set-password or reset links anywhere.** Every new or reset account, members included, gets a
  temporary password, shown once. The user signs in with it and must set their own password before doing
  anything else. It expires after 72 hours if unused.
- **Resets:** gym staff reset members, the owner resets staff and coaches, the superadmin resets owners.
- **WhatsApp messages contain no link or password.** Staff give the temporary password in person.
- **No emails are sent.** Email logins are created already confirmed.
- **Never reset, drop or delete existing database data.**

## Decided before Phase 1

- Only the owner can give a discount, including at signup approval.
- "Expiring" means 7 days before expiry. Reminder timings are separate.
- The owner's assistant is at `/assistant`. Every gym page address starts with the gym's permanent slug.
- One `/login` page for everyone. The superadmin also needs an authenticator app code.
  Since Task 17 this can be off in development, with `SUPERADMIN_MFA=false`.
- Test accounts: one per role in each demo gym, same password, kept only in `backend/.env`.
- A member joining a second gym is not supported.
- Cancelling a personal training (PT) booking cancels its charge if unpaid.
- Support access lasts 24 hours at most. The Supabase Data API is off.
- Attendance is version 2 (changed in Task 20: check-in is built, without check-out). No CI/CD, no error-tracking service; structured logs instead.
- WhatsApp runs on a fake sender until a real Meta app is connected.
- Assistant: Gemini through the `AI_` variables, easy to change. Only made-up data is sent.
- Design: clean, mobile-first, one accent colour (yellow since Task 19), light and dark. No logo yet.
- Everything runs locally. Hosting, production, backup drill, terms and privacy notice come later.
- All 10 assumptions in the scope are accepted.
- Reminders: 2 days before, on the day and 3 days after expiry, at 10:00. Signup requests expire in 7 days.
  The assistant allows 30 messages per user per day.
- Each plan has an "includes personal training" tick box.
- Screens and reminders are English only. Only the assistant uses Roman Urdu.

## Phase 1 answers

### Sign-in and accounts
1. Sign-in goes through our API, which passes the session to the browser.
2. Limits: 5 wrong passwords per account in 15 minutes and 20 per internet address, counted in the database.
3. One login belongs to one gym. There is no gym picker.
4. Replaced by the reset rule above.
5. Replaced: there are no links.
6. Staff can change a member's phone number. The login changes with it, and it is logged.
7. Pakistani mobile numbers only, saved as `+92300...`.
8. The superadmin login is `superadmin@example.com`.

### Superadmin
9. Each gym has a monthly fee and due day. Since Task 20 the superadmin creates each invoice by hand. Demo fee: Rs 5,000.
10. Support access opens the gym's members and fees to view, plus the import tool.

### Gym setup and members
11. A one-month plan from 1 January ends on 31 January, last day included.
12. The owner can export members to Excel (CSV until Task 20). Deleting a member removes the name, phone and login but keeps payments.
13. Logos: PNG, JPG or WebP up to 2 MB, in private storage.

### Fees
14. Renewal uses the plan's current price. The plan can be changed while renewing.
15. A charge is due on the membership's start date.
16. Nobody can pay more than they owe. Payments go to the oldest dues first.
17. Only the owner can cancel a membership. Its unpaid charges are voided. No refunds.
18. Freezes start today or later, with no maximum. Resuming early gives back the unused days.
19. Staff see only their own cash for today. The owner sees everyone's.
20. Receipts are a printable page plus a WhatsApp message. No PDF.

### Import
21. Unclear dates are flagged. The importer chooses the date format for the file.
22. Unknown plan names are matched to an existing plan or created.
23. Past payments are paid history, left out of daily cash totals. They use receipt numbers.
24. `.xlsx` and `.csv`, up to 5,000 rows and 5 MB.

### WhatsApp
25. The real Meta code is written, switched off and marked untested.
26. Reminders for unpaid and part-paid dues exist (3 days after the due date) but start switched off.
27. The counter QR replies with expiry date, dues and last receipt, for every member on that number.
28. The automatic reply is sent once per person every 24 hours. STOP opts out, START opts back in.
29. After a reconnect, held messages over 24 hours old are cancelled.
30. Failed messages are retried after 1, 5 and 30 minutes, then shown on the dashboard.

### Signup
31. Posters use `/join/<code>`.
32. A request needs some payment to be approved, unless the total is zero.
33. If the phone number exists, staff choose: renew that member, or add a family member without a login.
34. Limits: 3 requests per phone per day and 30 per hour per internet address.

### Coaches and booking
35. Staff assign general trainers. Members book personal trainers. "Both" can do either.
36. An assigned trainer's slot is on every day the coach works, 30 days ahead, never past expiry plus grace.
37. An assigned trainer adds no charge by itself. Staff add a PT charge if needed.
38. The PT fee is the coach's full monthly fee per series, even for a shorter one.
39. Cancelling PT cancels the charge only if nothing is paid and no session has taken place. Otherwise the owner decides.
40. The cancellation limit applies to members only.
41. A coach cannot book a brand-new client.

### Assistant
42. Documents: PDF, Word and text up to 10 MB, or typed in.
43. Each gym has 2 million tokens a month. The superadmin can change it.
44. Pass mark: 45 of 50 questions. Every attempt to get another person's data must fail.
45. Embedding size: 768.

### Design and testing
46. Teal accent, light theme only. (Task 19 changed this: yellow accent, light and dark.)
47. Browser and load tests use their own gyms, named "Test ...". They stay afterwards.
48. New rules apply from now on. Existing demo records are not altered.

## Change to F7: approval before personal training (Task 06)

In gyms with a separate training fee, this replaces answers 38 and 39 for new bookings. It also replaces the
scope's rule that a separate-fee booking is confirmed before cash is paid.

- The member requests a coach, or the desk does it for them. The monthly fee is added to the dues at that moment.
- Once it is fully paid, the owner approves one month with that coach. Only then can anyone book, staff and
  owner included. Bookings in that month add no further fee, and cancelling one removes none.
- The month starts on the approval day. A request for the next month follows on. Since Task 09 it can be made only
  in the last 7 days.
- Payments still go to the oldest dues first (answer 16). An unpaid request does not count as overdue for
  "no new bookings while dues are overdue".
- If the payment is voided after approval, new bookings stop until it is paid again. Booked sessions stay.
- A freeze or an expired membership does not extend the month.
- Gyms that include training, daily trainers and existing bookings work as before.

## Change to F7: missed sessions (Task 07)

- A session is missed when its coach marks it. Unmarked sessions show "Ended". Only the coach marks conducted.
- A missed session can be rescheduled once, within the same approved month, without a new approval or fee. Older
  bookings use their own dates and daily slots 30 days.

## Change to F6 and F7: rescheduling and cancelling (Task 08)

This replaces answer 40, and the scope's rule that staff move sessions to another coach.

- Months stay unlimited in sessions. An owed replacement is a visible promise with its own button.
- Coach and member must agree on a new time, and the old one stands until then. Owner and staff change it at once.
- The cut-off binds coach and member for rescheduling, and the member for cancelling.
- A request nobody accepts in time expires and changes nothing. The requested time is not reserved.
- A member reschedules a coming session once, counted when the coach accepts. A coach has no limit.
- Owner or staff answer for someone without a login. The person who asked can withdraw.
- A replacement is owed when the coach or gym cancels, inside the same month. If no free time is left it is lost,
  and the screen says so first. A freeze, an expired membership or an ended daily slot owes nothing.
- "All remaining" is for bookings. Coach and member cancel daily slots one day at a time.
- Only the owner moves a member to another coach (since Task 20 also staff, if the coach is not working): everything still to come, with no new fee. Times the new coach
  cannot do are listed first, then cancelled with a replacement owed.
- Changes show in the app only, with the name and role of who made them. Notes cannot be edited. Deleting a
  member removes the notes they wrote.

## Change to F5, F6 and F7: one coach fee, and coach-only hours (Task 09)

This replaces the scope's rule that owner and staff manage a coach's weekly hours.

- The coach fee is charged once per approved month. Rescheduling, cancelling, replacements and a change of coach add
  nothing.
- The next month with the same coach can be requested in the last 7 days of the approved month, one month ahead.
- The fee is named and confirmed on screen before a request adds it.
- Only the coach sets their weekly hours. Owner and staff see them. An owner or staff member who also has a coach
  profile sets the hours of their own profile only.
- Coach, owner and staff all still set days off.
- There is no exception for a coach without a login. A new coach cannot be booked until they have signed in and set
  their hours. If a login is switched off, the last hours stay.
- A paid booking from before approvals (member m3, 25 Dec 2026) became an approved month, with no new charge.

## Audit log kept for 24 hours (Task 11)

This overrides the scope's audit log, and the rule "never delete existing data", for audit log entries only.

- Entries older than 24 hours are deleted for good, every hour, inside the database. An entry can be up to 25 hours old.
- Support access entries are included. The scope lets the owner see each opening; now they can see it for one day.
- After a day nobody can look up who archived or deleted a member, reset a password, or changed a phone number, settings
  or hours. Payments, voids and discounts still name the person, because those records keep it themselves.
- Nobody can edit an entry or choose which ones are deleted.
- Session changes, message delivery, payments, fees and members are kept as before.

## Dates with times (Task 12)

- When something happened is shown as "26 Dec 2026, 12:15 am", in Pakistan time. Due dates, membership dates and session
  times stay as they were. Gyms have no time zone setting of their own.
- Only stored times are shown. Discounts have a time from Task 12 on. Imported payments show only their day.
- The training approval that migration 0029 made for an older booking shows no time of asking or approving.

## Look and layout of the web app (Task 15)

- Teal is only for the main action and the current page. Green, amber and red are only for status.
- Lists lie on the page with thin lines. A box is only for something that needs action, and never inside another box.
- One main button per section or dialog. Less used actions are in a "More" menu.
- Archivo, for headings and amounts, is loaded with `next/font`, so the app serves the files itself. Building the app
  needs internet for this. All other text uses the device's own font.
- Every confirmation is our own dialog (`confirm` on `ActionButton`, or `ConfirmDialog`). Its buttons name the action.
  The browser's own confirm box is not used.
- The coach's schedule opens on today. In a week, a session shows time, person and status, and opens with a tap.
- The member's Training page shows one step at a time: pay at the desk, wait for approval, book, or request.

## Edge case fixes (Task 20, part A)

The numbers are those of `docs/reports/18-edge-case-check.md`.

- **Money.** Every payment is cash at the desk, from members and from gym owners. Gym invoices are created by hand.
  Nothing is charged or created automatically. After reactivating a gym, the invoice offered is due in 7 days.
- **Freeze (2, 39).** The box says how many booked sessions a freeze cancels, before it is saved. No replacement is owed.
  A frozen day, a day without a membership and a day after it ends cannot be booked. A gap between two memberships counts
  as such a day (38), and so does a freeze that is only planned.
- **Archived debt (3).** "Still owed" is for members who are not archived. "Owed by archived members" is shown apart, to the
  owner only. To take cash from an archived member, bring them back first.
- **Owner or staff who coach (6).** They finish their own sessions and answer requests like any coach.
- **Reminder times (7).** A reminder at or after the time messages stop is refused, and so is an earlier stop time.
- **Send again (8).** Only on the day the message was made, in Pakistan time, and never to someone who stopped messages.
- **Join requests (9, 27).** A newer request with the same name and number replaces the waiting one. The desk cannot approve
  one that changed while it was open. If the plan was archived, the desk chooses another.
- **Coach not working (10, 14).** The box says how many members and sessions are left behind. The owner can move the members
  at once, and the desk later. Staff may move members only away from a coach who is not working.
- **Working hours (13).** Hours that touch count as one block. Hours past midnight are still not possible.
- **Active members (26)** means active, expiring and frozen, not grace, on Today and in the superadmin's Analytics.
- **Coach requests (31).** A member can withdraw one while nothing is paid. Its fee is voided and stays in the history. Open
  requests with several coaches are allowed, but only one for each coach.
- **Sign-in lock (34)** stays at 15 minutes.
- **Stopping messages (37).** "stop", "please stop", "stop messages" and "unsubscribe" all count, in any case.

## Check-in and owner analytics (Task 20, part B)

This moves check-in from version 2 to now.

- **Who:** owner and desk staff. Coaches, members and the superadmin do not see check-ins.
- **One tap** after finding the member. There is no check-out, so the numbers are arrivals, not people inside.
- **Exercise type** is optional, one of strength, cardio, class or personal training. Empty shows as "Not recorded".
- **Undo** works on the same day, in Pakistan time. The check-in stays on record with who undid it, and is not counted.
- **Expired or frozen:** a red warning with "Check in anyway". The name of who pressed it is kept. The same warning shows for
  members without a membership, or whose membership has not started. Members in their grace days need no warning.
- **Second time on a day:** allowed after "Already checked in at" and the time.
- **New:** the member's first membership was added on these days. Imported memberships are not new.
- **Renewed:** another one was added, at the latest on the last day of grace.
- **Lost:** the last day of grace passed without a renewal. The day counted is that last day. A cancelled membership counts
  for nothing here, neither as new nor as lost.
- **Returned:** a membership was added after being lost.
- **Grace days** are those set today. Changing them changes the past numbers too.
- **Busy and quiet:** hours use the total of the chosen days. Weekdays use the average, because a month can hold five Mondays
  and four Tuesdays. Closed hours and days are left out if the gym has set opening hours. Averages start on the day of the
  gym's first check-in.
- **Coach time:** hours booked against each coach's weekly hours of today, less days off. Older weekly hours are not kept.
- **Period:** the last 30 days at first, and at most one year.
- There are no staff shifts. Coaches still set their own hours.

## Permissions granted

A. Apply new migrations to the development project. B. Create the `repdesk_worker` login. C. Add
`WORKER_DATABASE_URL`, `ENCRYPTION_KEY`, `TEST_ACCOUNT_PASSWORD`, `WEB_URL` and `WHATSAPP_MODE` to
`backend/.env`, and the publishable key to `frontend/.env.local`. D. Create test logins and one private
storage bucket, and delete only my own test ones. E. Send made-up data to Gemini. F. Install the listed
packages, run local servers and tests, and use subagents.

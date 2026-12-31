# Task 18: Edge case check of the whole app, final report

30 Dec 2026. Branch `staging`. Read-only. Nothing is committed, and this file is the only change.

## 1. Summary

Asked for: find where the app can fail or behave out of place, for every role, screen, API route, database rule and
background job, without changing anything.

Done: I read all the code and compared it with the scope, `docs/architecture.md` and `docs/decisions.md`. Then I ran what
could be run without a write.

| Severity | Findings | Proved | Partly proved | Read in the code only |
|---|---|---|---|---|
| Critical | 0 | | | |
| High | 2 | 1 | 0 | 1 |
| Medium | 10 | 2 | 4 | 4 |
| Low | 28 | 9 | 2 | 17 |

I found no way for one gym or role to read another's data, and no wrong total in the data I checked.

Fix first: number 2 (booked sessions that disappear), number 1 (a slow assistant holds up every gym) and number 3
(archiving hides debt).

"Proved" means I saw it happen with a read-only copy of the API, the real rows, or the real screens with made-up replies.
"Read in the code only" means it follows from the code but I did not see it happen, because it needs a write.

## 2. Findings

### High

**1. A slow assistant can hold up every gym. Proved.**
- Role and screen: a member or owner on Assistant. Everyone in every gym feels it.
- Steps: the AI service is slow. Several people ask questions that need the gym's documents.
- What happens: each question keeps a database connection while it waits for the AI. The API has 8. With a made-up slow AI
  and a pool of 3, three questions made another gym's page take 9.9 seconds instead of 0.7. One question can wait up to
  about two minutes (three tries of 40 seconds).
- What should happen: no connection is held while waiting for the AI, as the comment in the code promises.
- Code: `backend/app/modules/assistant/tools.py:74`, `assistant/router.py`

**2. A session booked inside a planned freeze is confirmed, then disappears. Read in the code only.**
- Role and screen: member, coach, staff or owner. Freeze on the member page, then Book training.
- Steps: freeze a member from next Monday to Wednesday. Today, book training for that Tuesday.
- What happens: the booking check looks only at a freeze that is running today, so it accepts the day. Within about a
  minute the worker cancels the session. It is not in the history, no replacement is owed and nobody is told.
- What should happen: the day is refused with "The membership is frozen on this day". Your rule that a freeze owes no
  replacement can stay.
- Code: `backend/app/modules/booking/router.py:170`, `supabase/migrations/0019_booking.sql:160`

### Medium

**3. Archiving a member hides what they owe. Proved.**
- Role and screen: owner and staff, member page, Archive.
- Steps: archive a member who owes money. Look at "Still owed" on Today and at Fees > Who owes money.
- What happens: the box says only "They can no longer see their page. You can bring them back." The debt then leaves every
  total. In one gym's rows, 186 archived members owe Rs 633,000 together, while "Still owed" shows Rs 3,000.
- What should happen: the box names the amount, the membership and the coming sessions. The owner can find archived debt.
- Code: `frontend/app/[gym]/members/[id]/page.tsx`, `backend/app/modules/reports/router.py:80`

**4. A freeze ended by two people at the same moment takes the days off twice. Read in the code only.**
- Role and screen: owner and staff, member page, End freeze.
- Steps: two people press End freeze for the same member at the same time.
- What happens: both read the freeze before either has the lock. The second one takes the unused days off again, so the
  member loses paid days. One after the other is safe.
- What should happen: the second person is told that the freeze is already over.
- Code: `backend/app/modules/fees/service.py:241`

**5. Cancelling a membership leaves its planned freeze behind. Read in the code only.**
- Role and screen: owner, member page, Cancel membership.
- Steps: a member has a planned freeze. Cancel the membership, start a new one and book a session inside the old freeze days.
- What happens: the worker cancels that session because of the old freeze.
- What should happen: a cancelled membership's freeze has no effect.
- Code: `supabase/migrations/0019_booking.sql:160`

**6. An owner or desk staff member who is also a coach cannot finish their sessions. Partly proved.**
- Role and screen: owner or staff with a working coach profile, Schedule.
- Steps: give the owner a coach profile, book a session with them and let it end.
- What happens: the same ended session shows "Mark as conducted" to a coach (1 button) and nothing to an owner (0 buttons).
  That was seen on screen. In the code, the API refuses it too, and nobody can answer when a member asks such a coach for a
  new time.
- What should happen: they can do what other coaches do, or the app does not offer them a working coach profile.
- Today two such profiles exist and both are switched off, so nobody is affected now.
- Code: `frontend/components/schedule/calendar.tsx:76`, `backend/app/modules/booking/router.py:455`, `app.coach_id()`

**7. Some reminders can never be sent, and the app does not say so. Partly proved.**
- Role and screen: owner, Messages > Reminders and Settings > Rules.
- Steps: sending stops at 21:00. Save a reminder for 22:30.
- What happens: the screen sends it without a warning and the API's checks accept it (both seen). In the code, a reminder
  goes out only before the stop time, so this one never does. A reminder also belongs to one day: if the worker is off that
  whole day, it is not sent later.
- What should happen: the form refuses a time after sending stops, also when the stop time is made earlier.
- Code: `backend/app/worker/reminders.py:15`, `backend/app/modules/whatsapp/router.py:48`

**8. "Send again" can reach a member who wrote STOP. Read in the code only.**
- Role and screen: owner and staff, Messages, a failed message.
- Steps: a message fails. The member replies STOP. Press Send again.
- What happens: the message goes back in the queue without checking consent or age. The sender looks every few seconds, and
  the clean-up that removes such messages runs once a minute, so the message can leave first.
- What should happen: Send again refuses a member who stopped messages, and very old reminders.
- Code: `supabase/migrations/0017_whatsapp.sql:101`

**9. A corrected join request keeps the first plan. Read in the code only.**
- Role and screen: visitor on the join page, then staff on Members > Join requests.
- Steps: send the form with the monthly plan. Go back, choose three months, send it again with the same name and number.
- What happens: the visitor reads that the request is saved, with the new price. The desk still sees the first plan and date.
- What should happen: the newer choice replaces the waiting one, or the page says that a request is already waiting.
- Code: `supabase/migrations/0018_signup.sql`, `app.submit_signup`

**10. Switching a coach to "not working" does not mention their coming sessions. Partly proved.**
- Role and screen: owner, Settings > Staff and coaches, Edit coach.
- Steps: untick "Working now" for a coach who has sessions booked.
- What happens: the box gives no warning (seen). In the code, the sessions stay booked with that coach, and members cannot
  move them.
- What should happen: the box says how many sessions are coming and offers to move them.
- Code: `backend/app/modules/gyms/staff.py:150`, `frontend/components/settings/team.tsx:195`

**11. "Add a fee" can charge twice when the internet drops. Partly proved.**
- Role and screen: owner and staff, member page, More > Add a fee.
- Steps: press Add fee. The fee is saved but the answer is lost, so an error appears. Press again.
- What happens: two requests go out with nothing that marks them as the same (seen). In the code, the API saves each one. Take
  payment and Renew carry such a mark. A normal double click is safe: it sent one request.
- What should happen: the second request is recognised, as with payments.
- Code: `backend/app/modules/fees/router.py:191`

**12. A temporary password can vanish before anyone writes it down. Proved.**
- Role and screen: owner and staff, member page and New member.
- Steps, first way: reset a password while the internet is weak. The password shows, the page behind it reloads, the
  reload fails, and the whole page with the password is replaced by "Cannot reach RepDesk".
- Steps, second way: press Add member, then Escape while it is saving. The member is saved, and no password is ever shown.
- What should happen: the password box stays until it is closed, and a box cannot be closed while it is saving.
- Way around: reset the password again.
- Code: `frontend/app/[gym]/members/[id]/page.tsx`, `frontend/lib/hooks.ts`, `frontend/components/ui.tsx`

### Low

| No. | Role and screen | Steps | What happens | What should happen | Proof |
|---|---|---|---|---|---|
| 13 | Coach, My hours | Save 9:00 to 12:00 and 12:00 to 15:00. Book one hour at 11:30 | Refused: "The coach does not work at this time". With 9:00 to 15:00 it works. Hours past midnight are refused too | Touching hours count as one | Proved |
| 14 | Owner, Settings > Staff and coaches | Turn off a coach's access | The box says "It stops now." The coach stays listed and bookable until "Working now" is also unticked. Your Task 09 decision keeps the hours, but the box does not say so | The box says it, or offers both | Words proved, rest from the code |
| 15 | Anyone whose access is off or whose gym is paused | Open the app while signed in | Only an error and "Try again", no Log out. Opening `/login` by its address still works | A Log out button | Proved |
| 16 | Owner and staff, member search | Type a 12-letter name | One search for each letter, each about a second. I counted 22, because the development server doubles many of them | Wait until typing stops | Proved |
| 17 | Any role, by address or a very large value | A hidden NUL character in a search or name, a huge page number, the date 31 Dec 9999 | "Something went wrong" (error 500) | A normal "not valid" message | Proved |
| 18 | Staff, phone field | Mix English and Urdu digits in one number | The API's check accepts it. The database rule would then refuse it as "Something went wrong" | Convert or refuse it clearly | First part proved, rest from the code |
| 19 | Staff, member details | Join date in the year 0001 | The API's checks accept it | Refuse impossible dates | Proved up to the save |
| 20 | Visitor, join page | Open a link with a broken code | "Code: String should match pattern '^[a-z0-9-]{6,40}$'" | "This link does not work. Ask at the desk." | Proved |
| 21 | Owner on Imported members, superadmin on Gyms | File name of 52 letters without a space, email of 60 letters, gym address of 40 letters, on a phone | The page scrolls sideways: 175 px, 46 px (at 375 px) and 48 px (at 320 px) | Long words break onto the next line | Proved |
| 22 | Member and owner, Assistant | The AI never answers | "Looking it up" was still there after 32 seconds, with no way to stop | A time limit with a message | Proved |
| 23 | Owner and staff, Today | Leave the page open past midnight | It keeps yesterday's date and numbers until it is reloaded | It refreshes on the new day | Proved with a made-up clock |
| 24 | Staff, poster | Print the poster from `localhost` | The QR code holds the address the page was opened with, so a visitor's phone cannot open it | The public address, or a warning | Code |
| 25 | Member and owner, Assistant | Press New chat, then reload | The old chat is back | The new, empty chat | Code |
| 26 | Owner Today, superadmin Analytics | Compare "Active members" | The owner's number leaves out members who are expiring or in grace. The superadmin's includes expiring and frozen members | One meaning, or two names | Code |
| 27 | Staff, Join requests | Archive a plan that a waiting request uses, then approve it | It cannot be approved, and staff cannot choose another plan | Let staff choose a plan | Code |
| 28 | Superadmin and owner, Messages | A test message fails | It counts as failed for good and has no "Send again" | Leave tests out of the count, or let them be dismissed | Code |
| 29 | Superadmin, gym page | Wrong owner email; reactivate a gym late in the month; reopen an invoice | The email cannot be corrected, the new invoice is overdue at once, and the note is erased | Edit the email, set a fair due date, keep the note | Code |
| 30 | Staff, assigned trainers | Two people assign a daily slot to one member at the same moment | Both can be saved | The second is refused | Code |
| 31 | Member, coach requests | Ask for a coach, then change your mind or ask several coaches | The member cannot withdraw it, and each request adds its own fee | A withdraw button | Code |
| 32 | Superadmin, Import | Undo an import after one member was changed; or fix rows that had errors | The whole undo is refused, and error rows need a new file | Name the members in the way | Code |
| 33 | Staff, New member and approving a request | The answer is lost and the button is pressed again | No double member, but no temporary password is shown | Say "Reset the password to see one" | Code |
| 34 | Everyone, sign in | Five wrong passwords for a number, by anyone who knows it | That person is locked out for 15 minutes | Your choice: this also protects accounts | Code |
| 35 | Owner, export | Open the member file in Excel | Excel can drop the first 0 of phone numbers | Store phone numbers as text | Code |
| 36 | Owner and staff, Edit details | Two people edit one member; or tick WhatsApp consent after a STOP | The last save wins. The tick cancels the STOP without a warning | Warn in both cases | Code |
| 37 | Member, WhatsApp | Reply "please stop" instead of "STOP" | Only the exact word works | Accept common forms | Code |
| 38 | Member, booking | Leave a gap between two memberships | Days in the gap can be booked | Refuse them | Code |
| 39 | Owner and staff, Freeze | Freeze a member who has sessions booked | The box does not say that those sessions are cancelled with no replacement | Say how many | Code |
| 40 | Superadmin, WhatsApp (real Meta only) | Meta approves or rejects a message template | The app sees it only after "Refresh status" is pressed | Check by itself | Code |

### Checked and fine

- **Roles:** 686 requests by the wrong role, by nobody signed in, and by the right role at the other gym's address, over
  all 128 routes. All were refused.
- **Gyms:** 10 people from 5 gyms against 36 tables and views. Each saw 0 rows of any other gym, also when claiming to be in
  another one. Members saw only their own payments, sessions and chats. Someone not signed in saw nothing.
- **Money in the rows of 4 gyms:** no overpaid fee, no payment that does not add up, no negative balance, no missing or
  double receipt number, no overlapping membership or session.
- **Today against the lists:** every number matches in both demo gyms. Staff get no cash totals and cannot open another day's cash.
- **Dates:** 31 Jan, 31 Aug and 31 Dec plus one month end correctly.
- **Double clicks:** Take payment pressed three times in the same instant sends the same mark each time, so it counts once.
- **Layout:** 36 of 44 signed-in views, and the join and sign-in pages, fit at 320, 375, 768 and 1280 px with very long names. The rest are number 21.
- **Light and dark:** text contrast is at least 4.5 to 1 on 13 screens in both modes.
- **Supabase sign-up:** open sign-up is off.

## 3. Root cause

Not one bug. Three causes repeat:
1. A later step does not look again at something that changed: numbers 2, 4, 5 and 8.
2. The confirm boxes do not say what else happens: numbers 3, 10, 14 and 39.
3. A reload that fails replaces the page instead of keeping it: number 12.

## 4. Files created or changed

Only `docs/reports/18-edge-case-check.md`. My temporary files were outside the project and are deleted.

## 5. Database changes and migrations

None. Every query of mine ran in a read-only transaction. A trial write in the API copy was refused by the database. I opened
pages of your running web app, but all their requests to the API and Supabase got made-up replies.

## 6. Tests

- Passed: the checks under "Checked and fine".
- Failed: the findings marked "Proved".
- 29 of 144 requests with another gym's record ids were stopped by my read-only lock before the app could refuse them. For
  those, the gym check is read in the code only. They are manual test 3.
- Edge's page crashed five times during my checks, on different pages. Each page had worked or then worked in another run. I
  think it is the test browser on this PC, but I did not find the cause.
- One normal request to my API copy failed with "Something went wrong". I did not catch the cause. Eight later ones worked. My
  connection to Supabase had dropped a little earlier, so that is the likely reason.
- Not run: the backend and browser test suites, because they write to the shared database. You approved this.

## 7. Not checked

- Real WhatsApp messages, Meta's templates and real AI questions. The slow AI was a made-up one.
- A built (production) version of the web app, a real phone, Safari, Firefox and screen readers.
- Two people acting at once, on the real database.
- Password change, file upload and import from start to finish.
- Heavy use by many gyms.
- What happens in the database after a save, for every finding marked "Code".

## 8. Manual tests

Use test members in a demo gym. These tests write to the shared database.

**Owner**
1. Freeze a test member from next week, then book training inside those days. Wait two minutes. Is the session still there? (2)
2. Open the same frozen member in two browsers and press End freeze in both together. Was the expiry date moved once? (4)
3. Copy a member page's address from one gym and open it while signed in to the other. It must be refused.
4. Archive a test member who owes money. Compare "Still owed" before and after. (3)
5. Untick "Working now" for a coach with a coming session. As the member, try to move it. (10)
6. Set a reminder two minutes ahead, inside the sending hours. Then one after the stop time. Only the first may appear in Messages. (7)

**Desk staff**
1. On 31 December, leave Fees and Today open past midnight. Then take a payment. The receipt must have 1 January. (23)
2. On 31 December and 1 January, compare "Cash this month" before and after midnight.
3. Renew a membership that ends on 31 January. The new end date must be in February.
4. In Chrome's developer tools choose Network > Offline just after pressing Add fee. Go online and press again. Count the fees. (11)

**Coach**
1. Save 9:00 to 12:00 and 12:00 to 15:00, then try to book 11:30 for one hour. (13)
2. Two coaches: ask two members to book the last free time together. Only one may get it.

**Member**
1. Ask for a new time just before the limit in Settings > Rules, then just after it.
2. Turn on flight mode while pressing Book. Turn it off and look: there must be one booking.

**Visitor**
1. Send the join form twice with a different plan. See which plan the desk gets. (9)
2. Scan the printed poster with a phone. (24)

**Superadmin**
1. Pause a test gym while its owner is signed in. See what the owner can do. (15)

## 9. What you need to do next

1. Choose what to fix.
2. Run the manual tests, starting with owner 1 and 2. Staff 1 and 2 fit tomorrow night, the last night of the month and year.
3. Commit when you are ready: this report and the earlier, uncommitted Tasks 17 and 19.

No restart is needed.

## 10. Suggestions, not implemented

1. First: 2, 5 and 39 together, because they are one rule about freezes. Then 1, 4 and 3.
2. Then 8, 11, 9, 12, 7 and 10. Each looks like a small change.
3. The low ones when their screen is changed anyway. 15, 20 and 21 are quick.
4. The database has 34 gyms, most of them without data, probably left by browser tests. Decide whether to keep them.

## 11. Open questions

1. **Debt of archived members (3).** Example: a member leaves owing Rs 3,000 and you archive them. Should Rs 3,000 stay in
   "Still owed", or be shown apart as "Owed by archived members"? I suggest apart.
2. **Owner as coach (6).** Example: the owner trains two members. Should the owner be able to mark those sessions, or should
   an owner never be a coach in the app? I suggest letting them mark.
3. **Join request sent twice (9).** Example: a visitor sends "Monthly", then "3 months". Should the desk see only the newer
   one? I suggest yes.

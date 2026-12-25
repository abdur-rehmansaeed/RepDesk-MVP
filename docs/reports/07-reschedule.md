# Task 07: Missing session, missed sessions and rescheduling

## 1. Summary

- **25 Dec:** no session was ever created for that day, so the coach's schedule was right to show nothing. The app
  gave a misleading start date, which is fixed.
- **Missed sessions:** a coach can mark an ended session as missed. The coach or the client can then reschedule it
  once. A session the coach has not marked shows "Ended".
- **Tests:** all the new tests pass. Six older ones fail because of data in the demo and test gyms (section 4).

## 2. Root cause

**Why nothing showed on 25 Dec at 1:30 pm**

1. On 25 Dec at 12:54 pm, the coach's login booked client "m3" for **Mondays** at 1:30 pm, from 25 Dec to 24 Jan.
2. 25 Dec 2026 is a Friday. The coach works on Monday, Tuesday and Thursday only. So the first session was
   **Monday 28 Dec, 1:30 to 2:30 pm**.
3. That booking made four sessions. The client's login cancelled those of 4, 11 and 18 January at 12:58 pm. The
   one on 28 Dec is still booked.
4. There was no training approval either. Approvals did not exist until Task 06, later that day. The owner's login
   recorded a payment of Rs 8,000 at 12:59 pm, which may be what looked like an approval.

Checked again after building: the database has no session on 25 Dec, not even a cancelled one, and the coach's
schedule shows m3 on 28 Dec.

**Why it was confusing:** the booking read "Mon at 1:30 pm · 25 Dec to 24 Jan", as if it started on 25 Dec. Lists
now start from the first real session. The booking form says, for example, "First session: Mon 28 Dec".

**The "1 Issue" badge:** the web app's log shows one repeated warning: something adds the word `vc-init` to the page
before it loads. That is not in our code, so it is most likely a browser extension. The badge did not appear in a
clean browser. It is a development-only warning, does not hide sessions, and needed no code change.

## 3. Files changed

- **Created:** `supabase/migrations/0027_missed_sessions.sql` (applied with your approval),
  `backend/tests/api/test_missed.py`, this report
- **Backend:** `app/modules/booking/router.py`, `app/modules/coaches/router.py`, `app/core/permissions.py`
- **Backend tests:** `tests/api/test_booking.py`, `tests/api/test_access.py`
- **Frontend:** `components/schedule/calendar.tsx`, `components/schedule/booking.tsx`, `app/[gym]/book/page.tsx`,
  `lib/types.ts`
- **Browser tests:** `e2e/schedule.spec.ts`
- **Docs:** `architecture.md`, `schema.md`, `guides.md`

**Rules, checked by the database**

- Only the session's own coach can mark it, only after it has ended, and as conducted or missed, not both.
- Only that coach or that client can reschedule. The owner and staff see the status.
- One reschedule per missed session, with the same coach, no new approval and no new fee. If the new session is
  missed too, it cannot be rescheduled.
- The new day is within the approved month. Older bookings use their own dates, and daily slots get 30 days. It is
  never after the membership plus grace, or on a frozen day.
- If the payment for the approved month was voided, rescheduling waits until it is paid again.

The API also checks the coach's hours and days off. The database refuses double bookings.

## 4. Test results

| Check | Result |
|---|---|
| Backend tests | 230 passed, 5 failed, 1 skipped (it makes paid AI calls) |
| Browser tests | 18 passed, 1 failed |
| Web unit tests, lint, type check, build, Ruff | Pass |
| Eight attempts to reschedule one session at the same moment | Exactly one worked |

**Not tested in one run:** marking and rescheduling in the browser used simulated replies, because a session that has
already ended cannot be booked. The real rules are covered by the backend tests. Real missed sessions were also
checked on screen as coach and owner in the "Test Browser" gym.

**The six failures**

- Five are the same as in the Task 05 and 06 reports. They come from the demo member's login, the people added to
  Iron House and, most likely, its assistant use this month.
- One is new: `test_a_new_number_reaches_at_most_250_people_a_day`. My repeated test runs left five practice messages
  in the "Test Messages" gym, and the test allows for four in 24 hours. It should pass again after 12:46 pm on
  26 Dec, if the message tests are not run many times before then.

As before, the demo member borrowed a spare login for the backend run.

## 5. Steps to check

First restart the API and the worker: press Ctrl+C in each window, then run these from `D:\RepDesk-MVP\backend`, one
per window.

```powershell
.\.venv\Scripts\python -m app.main
.\.venv\Scripts\python -m app.worker
```

The first Iron House session you can try this on is m3's, after it ends on Mon 28 Dec at 2:30 pm. Marks cannot be
undone, so only mark it as missed if it was.

**Coach** (`/iron-house/coach/schedule`)
1. Tap › to see next week. m3 is on Mon 28 Dec at 1:30 pm.
2. After it ends, it shows "Ended", **Mark as conducted** and **Mark as missed**.
3. Tap **Mark as missed**. It turns amber and shows **Reschedule**.
4. Reschedule it to a day the coach works. The old session shows "Moved to …", and the new one shows "Replaces the
   missed session of …".

**Member** (`/iron-house/book`)
1. "Your bookings" starts from 28 Dec, not 25 Dec.
2. A missed session is in "Conducted and missed in the last 30 days", with **Reschedule** until it has been used.
3. There is no button to mark a session.

**Owner** (`/iron-house/schedule`)
1. The calendar shows "Ended", "Conducted", or "Missed" and where it moved.
2. There are no buttons to mark or reschedule.

## 6. Open risks

- A mark cannot be undone, so a wrong tap stays.
- If the coach does not mark a session, the client cannot reschedule it.
- If the replacement session is cancelled, the one reschedule is used up. The coach or desk can move it instead.
- A session missed on the last day of its approved month may have no day left to move to.
- Two missed test sessions stay in the "Test Browser" gym. They were left by the test with eight attempts, which
  adds one each time it runs.

**Suggestions (not implemented):** let the owner undo a mark, message the client when a session is marked as missed,
and give the tests their own gym. No commits were made for this task.

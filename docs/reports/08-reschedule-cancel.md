# Task 08: Rescheduling and cancelling between coach and member

## 1. Summary

- Coach and member now agree on a new time. One asks, the other accepts, and the old time stands until then.
- Owner and staff change or cancel any session at once. Everyone can see who did it.
- When the coach or the gym cancels, a replacement is owed. The screen says first if no free time is left for it.
- Only the owner can move a member to another coach, without a new fee.
- The database checks every permission, not only the screens. Migration 0028 was applied with your approval.
- **Tests:** all the new tests pass. Six older ones fail because of data in the demo and test gyms (section 4).

## 2. Files changed

- **Created:** `supabase/migrations/0028_reschedule_cancel.sql`, `backend/tests/api/test_changes.py`,
  `frontend/components/schedule/changes.tsx`, this report
- **Backend:** `app/modules/booking/router.py`, `app/modules/coaches/router.py`, `app/modules/fees/service.py`
  (freezing)
- **Backend tests:** `tests/api/test_access.py`, `test_booking.py`, `test_missed.py`, `test_training.py`,
  `tests/tenant_isolation/test_isolation.py`, `test_rules.py`
- **Frontend:** `components/schedule/calendar.tsx`, `booking.tsx`, `hours.tsx`, `requests.tsx`,
  `app/[gym]/book/page.tsx`, `lib/types.ts`
- **Browser tests:** `e2e/schedule.spec.ts`
- **Docs:** `architecture.md`, `decisions.md` (Tasks 07 and 08), `schema.md`, `guides.md`

## 3. Details the plan did not cover

- **Someone without a login:** owner or staff also answer for a coach without a login, not only for a member.
- **One session to another coach:** this is no longer possible for anyone. The owner moves everything still to come
  with that coach at once.
- **Older bookings** move only within their own dates, and daily slots up to 30 days ahead. Before, the desk and
  coaches could move them anywhere within the membership.
- **Replacements** are new sessions, so the member can reschedule each one once before it starts. A missed session
  still has one reschedule in total, even if a replacement in between was cancelled.
- **Missed sessions** that can still be rescheduled also go to the new coach when the owner changes it.

## 4. Test results

| Check | Result |
|---|---|
| Backend tests | 249 passed, 5 failed, 1 skipped (it makes paid AI calls) |
| Browser tests | 19 passed, 1 failed |
| Database rules in a throwaway local Postgres | 71 of 71 passed |
| Web unit tests, lint, type check, build, Ruff | Pass |
| Six attempts to reschedule one missed session at the same moment | Exactly one worked |

**How they were run:** the internet dropped once, the database ran out of connections once, and two tests blocked each
other. Every test affected was run again, so the results come from several runs. One new browser test failed in the full
run because of a session left by an earlier run. I corrected the test and it passed on its own.

**The six failures** are the same as in the Task 07 report: five from the demo member's login, the people added to Iron
House and its assistant use this month. The sixth, the test for 250 WhatsApp recipients a day, counts practice messages
from the last 24 hours. It should pass after a day without repeated test runs. As before, the demo member borrowed a
spare login for the backend run.

**Checked in the running app:** cancelling, rescheduling, freezing and ending a daily slot, in the "Test Browser" gym.

**Checked in another way:** the browser tests for missed sessions use simulated replies, because a session in the past
cannot be booked. Changing the coach was tested through the API and the database. In the browser I only opened its
dialog, because both demo gyms I used have one coach.

## 5. Steps to check

Refresh the browser page first. The API has already loaded the new code, and the worker needs no restart. In Iron
House, m3 has a session on Mon 28 Dec at 1:30 pm.

**Member** (`/iron-house/book`)
1. Tap **Reschedule** on a coming session, choose a time and add a note. It shows "New time asked" and the old time stays.
2. After the coach accepts, the session moves and **Reschedule** is gone.
3. Tap **Cancel**. The dialog says that no replacement is owed.

**Coach** (`/iron-house/coach/schedule`)
1. Requests are at the top, whatever week they are for. Tap **Accept** or **Decline**.
2. Tap **Reschedule** on a session. The member must accept it.
3. Tap **Cancel**. The dialog says until when a replacement is owed, or that it is lost.

**Staff** (`/iron-house/schedule`)
1. **Reschedule** and **Cancel** work at once for any coach.
2. Tap **Changes** on a session to see who did what, with the notes. There is no **Change coach** button.
3. Under **Bookings**, **Cancel booking** cancels all remaining sessions and says how many replacements fit.

**Owner** (`/iron-house/schedule`)
1. The same as staff, plus **Change coach** on a session and under **Requests**.
2. Iron House has one coach, so add a second one in Settings first. Sessions the new coach cannot do are listed
   before you confirm.

## 6. Open risks

- Sessions in a month are unlimited, so a member who cancels can book again. An owed replacement is a promise on
  screen, not an extra session.
- Nothing is sent when someone asks for a new time. If the other side does not open the app, the request expires.
- A requested time is not reserved, so someone else can book it first.
- If the coach is turned off before the gym cancels, no time can be found and the replacement is lost. Change the
  coach first.
- Staff can still end a daily slot and assign another trainer, as before. Only **Change coach** is for the owner alone.
- After a change of coach, the fee already charged keeps the old coach's name.
- When a coach change also cancels a session, those two lines can appear in either order in its history.
- The database allows 15 connections at once. During testing they ran out for a few minutes after the internet
  dropped, which can cause errors in the app. This was there before Task 08.
- My tests left some made-up members and sessions in the "Test Browser" gym.

**Suggestions (not implemented):** a WhatsApp message or a counter in the menu for new requests, and a limit on the
number of sessions in a month. No commits were made for this task.

# Task 09: Repeated coach fee, and coach-only hours

## 1. Summary

- **Fee:** rescheduling never added a charge. The **Request training** button did, each time it was used, even while
  a month with that coach was already approved. The database now refuses that.
- **Hours:** only the coach can set their weekly hours. Owner and staff see them. The API and the database enforce it.
- **m3:** the paid Rs 8,000 is now an approved month, 25 Dec to 24 Jan. No fee amount was added or changed.
- Migration 0029 was applied with your approval. No commits were made.
- **Tests:** all the new tests pass. Eight older ones fail because of data in the demo and test gyms (section 5).

## 2. Root cause of the repeated fee

I replayed rescheduling on m3's real booking and on an approved month, with everything rolled back.

| Step | Coach fee in the dues |
|---|---|
| Ask for a new time, accept, cancel, replacement | Unchanged |
| **Request training** in the same approved month | Another full fee each time |

- The button was always on the member's Training page. It did not say that a fee was added at once.
- A member who cancelled and wanted a new time would find that button, so it could look like rescheduling did it.
- Before Task 06, every new booking added the fee too. That is where m3's three charges came from.

**What stops it now**
- The database refuses a new request for the same coach while a month is approved, except in its last 7 days, and
  only for one month ahead. The message gives the first possible date.
- The screen shows that date instead of the button. Otherwise it names the fee and asks to confirm.
- The app can no longer use the old database function that added a fee for each booking.

## 3. Charges found in the database (Rs 8,000 each)

| Member | Charge | State | What was done |
|---|---|---|---|
| m3 | 24 Dec 23:43 | Repeated, already cancelled | Nothing, not owed |
| m3 | 25 Dec 01:15 | Repeated, already cancelled | Nothing, not owed |
| m3 | 25 Dec 12:54 | Paid, correct | Linked to the new approved month |
| Lahore Fitness Member | 25 Dec 17:56 | Unpaid request, not a repeat | Left as it is, as you decided |

## 4. Files changed

- **Created:** `supabase/migrations/0029_fee_and_hours.sql`, this report
- **Backend:** `app/modules/coaches/router.py`
- **Frontend:** `components/schedule/requests.tsx`, `components/schedule/hours.tsx`, `lib/types.ts`
- **Tests:** `backend/tests/api/test_booking.py`, `test_changes.py`, `test_training.py`,
  `test_assistant_questions.py`, `frontend/e2e/schedule.spec.ts`
- **Docs:** `decisions.md`, `architecture.md`, `schema.md`, `guides.md`

## 5. Test results

| Check | Result |
|---|---|
| Backend tests | 249 passed, 7 failed, 1 skipped (it makes paid AI calls) |
| Browser tests | 19 passed, 1 failed |
| Migration rules in a throwaway local Postgres | 41 of 41 new checks and 71 of 71 from Task 08 passed |
| Web unit tests, lint, type check, build, Ruff | Pass |

**The eight failures**
- Six are the same as in the Task 08 report: the demo member's login, the people added to Iron House, its assistant
  use this month, and practice messages from the last 24 hours.
- Two are new. They expect one Iron House demo fee to be part paid, but it became fully paid on 25 Dec at 17:57 with
  the Rs 1,500 payment. The rules they test still work.

**Changed or run again**
- Tests that set a coach's hours as staff or owner now do it as the coach. The test with 100 people booking at once
  failed for that reason, was corrected and passed on two of three later runs. The one in between showed that it could
  not be run twice, which is fixed.
- The test "next month can be approved early" was removed, because that is no longer allowed.
- The dashboard browser test failed once, because another test added a member at that moment. It passed on its own.
- As before, the demo member borrowed a spare login for the backend run.

**Paid and approved before booking:** this still holds. The tests try to book as member, coach, staff and owner before
the request, before payment and before approval, through the API and directly in the database. All are refused. It does
not apply to daily trainer slots or to gyms where training is part of the plan, as decided in Task 06.

## 6. Steps to check

Refresh the browser page first. The API has already loaded the new code, and the worker needs no restart.

**Member m3** (`/iron-house/book`)
1. Under **Request a personal trainer**, the month is approved until 24 Jan. The next one can be requested from 18 Jan.
2. Book a session, then ask for a new time and let the coach accept it. The dues do not change.

**Coach** (`/iron-house/coach/schedule`)
1. Under **My hours**, change the hours and tap **Save hours**. This works as before.

**Staff and owner** (`/iron-house/schedule`)
1. Under **Coach hours**, the weekly hours are text, without **Save hours**. **Add time off** still works.
2. Under **Requests**, tap **New request** and choose m3. The form gives the date instead of a button.
3. Choose a member without an approved month. The form names the fee and asks to confirm. Tap **Cancel** to add nothing.

## 7. Open risks

- A request for a **different** coach still adds that coach's fee, because it is another month of training. To move a
  member without a fee, the owner uses **Change coach**.
- A new coach cannot be booked until they have signed in and set their hours. If a coach cannot sign in, nobody else
  can correct their hours. The desk can only add days off.
- The owner can still reset a coach's password and sign in as them. The rule cannot prevent that.
- The rule for the last 7 days was tested in a local copy of the database, because a test on the real one cannot move
  the date.

- My tests left made-up members and sessions in the "Test Browser" and "Test Messages" gyms. In "Test Messages", the
  test owner now also has a coach profile, switched off.

**Suggestion (not implemented):** a way for the owner to end an approved month early.

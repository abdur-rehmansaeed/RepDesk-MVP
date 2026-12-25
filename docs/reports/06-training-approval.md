# Task 06: Owner approval before personal training can be booked

## 1. Summary

In gyms with a separate training fee, personal training can now be booked only after the member has paid and the
owner has approved. One approval opens one month with one coach. The API and the database both check this. Gyms
that include training, daily trainers and existing bookings work as before. Of the six "Done when" items, 1 to 5
pass. Item 6 is not fully met: five older tests still fail because of the demo data, as in Task 05.

## 2. What was built

- **Request:** a member asks for a coach on the Training page, or the desk does it under Schedule > Requests. The
  coach's monthly fee is added to the dues at that moment.
- **Status:** "Waiting for payment", "Waiting for approval", "Approved" with its dates, or "Rejected" with the
  reason. The member, coach, staff and owner all see it. The coach does not see amounts.
- **Decision:** only the owner sees Approve and Reject. Approve appears once the fee is fully paid.
- **Booking:** the booking form lists only approved coaches and keeps the dates inside the approved month. It
  adds no further fee. A coach sees Book only for approved clients.
- **Database:** a new table that nobody can read or change directly, functions to request, approve and reject, and
  checks on every new booking and session.

## 3. Files created or changed

- **Created:** `supabase/migrations/0026_training_approval.sql`, `backend/app/modules/training/`,
  `backend/tests/api/test_training.py`, `frontend/components/schedule/requests.tsx`, this report
- **Backend:** `app/main.py`, `app/core/permissions.py`, `app/modules/booking/router.py`
- **Backend tests:** `tests/api/test_booking.py`, `tests/api/test_access.py`,
  `tests/tenant_isolation/test_isolation.py`, `tests/tenant_isolation/test_rules.py`
- **Frontend:** `components/schedule/booking.tsx`, `lib/types.ts`, and the `book`, `schedule` and `coach/schedule`
  pages in `app/[gym]`
- **Browser tests:** `e2e/schedule.spec.ts`
- **Docs:** `architecture.md`, `schema.md`, `guides.md`, `decisions.md` (the change to F7)

Existing tests that book training now get an approval first, or run as older bookings.

## 4. Commands to run

Migration 0026 is already applied. Restart the API and the worker: press Ctrl+C in each window, then run these
from `D:\RepDesk-MVP\backend`, one per window.

```powershell
.\.venv\Scripts\python -m app.main
.\.venv\Scripts\python -m app.worker
```

## 5. Verification results

| Done when | Result |
|---|---|
| 1. Nobody can book before approval, also not by calling the API directly | Pass. Direct database calls are refused too, for all four roles |
| 2. After payment and approval both can book in the month, and not after it | Pass. Tested on the last day and the day after |
| 3. Staff and coach cannot approve | Pass, in the API and the database |
| 4. Included gyms and existing sessions behave as before | Pass |
| 5. One gym cannot see or approve another gym's requests | Pass |
| 6. Existing tests, lint and builds pass | **Not fully.** Lint, types and build pass. Five older tests fail |

- **Backend:** 222 passed, 4 failed, 1 skipped (it makes paid AI calls). The PC ran low on memory during the run,
  so the last 68 tests ran separately. Every test ran.
- **Browser:** 16 passed, 1 failed. A new test covers request, payment, rejection, approval and booking.
- **Web:** 6 unit tests, lint, type check and build pass.
- **The five failures** are the same as in the Task 05 report. Two need the demo member's login, two expect only
  the original demo people in Iron House, and one most likely fails because Iron House has already used its
  assistant this month. For the backend run, the demo member borrowed a spare login, as in Task 05.

## 6. Decisions made

You approved the answers in the plan. The main ones:

- The month starts on the approval day and ends the day before the same date next month. Next month can be approved
  early and follows on.
- Payments still go to the oldest dues first. Part payments are fine, but approval needs the full fee.
- Rejecting an unpaid request removes the fee. If money was paid, it stays recorded and the owner can approve later.
- If the payment is voided after approval, new bookings stop until it is paid again. Booked sessions stay.

I added these, and told you before applying the migration:

- After a paid request is rejected, the member cannot request that coach again. This avoids charging them twice.
- A cancelled session cannot be switched back to booked, which would get around the approval.
- A month approved on 31 January runs to the end of February, like your plans.

## 7. Issues and risks

- **Iron House, m3:** the booking made on 25 Dec keeps its session on Mon 28 Dec. Its Rs 8,000 payment was made
  before approvals existed, so it is not an approved month. A new booking needs a new request, with a new fee.
- An approval cannot be taken back. Rejecting works only before approval.
- If unpaid-dues reminders are switched on, they also go out for a training request that is not paid yet.
- The browser tests leave small records in the "Test Browser" gym, as they did before.

## 8. What I need to do

1. Restart the API and the worker (section 4).
2. Decide what to do about m3's payment. You can discount a new request's fee to zero and then approve it.
3. Review the changes and commit them when you are happy. Nothing was committed.

## 9. Suggestions (not implemented)

- Message the owner when a request is waiting for approval, and the member when it is decided.
- Show the number of waiting requests on the owner's Today page.
- Let the owner end an approved month early.
- Remove the database function `app.add_pt_charge`, which nothing uses now.
- Keep the tests in their own gym, so using Iron House cannot break them.

## 10. Open questions

None for this task. Task 07 is waiting for your answers to the questions in its plan.

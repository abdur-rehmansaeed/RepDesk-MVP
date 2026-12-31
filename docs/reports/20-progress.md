# Task 20: checklist

Started 30 Dec 2026, finished 31 Dec 2026 (part A: `20-edge-case-fixes.md`, both parts: `20-final-report.md`). A tick means: built, and proved by a
test or a check that I ran. In part A the ticks come from that report; the full tests at the end check them again.

## Order

- [x] 1. Automatic gym invoices are off (migration 0034)
- [x] 2. Rest of part A
- [x] 3. Part B
- [x] 4. Full backend, frontend and browser tests
- [x] 5. Docs updated
- [x] 6. Final report

## Part A

- [x] Gym invoices by hand only. Existing invoices stay
- [x] Finding 1
- [x] Finding 2
- [x] Finding 3
- [x] Finding 4
- [x] Finding 5
- [x] Finding 6
- [x] Finding 7
- [x] Finding 8
- [x] Finding 9
- [x] Finding 10
- [x] Finding 11
- [x] Finding 12
- [x] Finding 13
- [x] Finding 14
- [x] Finding 15
- [x] Finding 16
- [x] Finding 17
- [x] Finding 18
- [x] Finding 19
- [x] Finding 20
- [x] Finding 21
- [x] Finding 22
- [x] Finding 23
- [x] Finding 24
- [x] Finding 25
- [x] Finding 26
- [x] Finding 27
- [x] Finding 28
- [x] Finding 29
- [x] Finding 30
- [x] Finding 31
- [x] Finding 32
- [x] Finding 33
- [x] Finding 34: stays as it is, by decision
- [x] Finding 35
- [x] Finding 36
- [x] Finding 37
- [x] Finding 38
- [x] Finding 39
- [x] Finding 40: only tested with a fake Meta

## Part B

- [x] B1 Owner and desk staff check a member in with one tap after finding them
- [x] B2 A wrong check-in can be undone the same day and stays on record
- [x] B3 Exercise type is optional: strength, cardio, class, personal training. "Not recorded" when empty
- [x] B4 No check-out
- [x] B5 Expired or frozen: red warning, "Check in anyway", and who pressed it is recorded
- [x] B6 Second check-in the same day after "Already checked in at" and the time
- [x] B7 "Lost" when the grace days end without renewal, "returned" when they come back
- [x] B8 Analytics page for the owner only, Pakistan time, for a period the owner chooses
- [x] B9 Busiest and quietest hours and days
- [x] B10 Bookings and coach time used
- [x] B11 Cash trend
- [x] B12 New, renewed, lost and returned members
- [x] B13 Membership types and exercise types
- [x] B14 Usable to plan coaches' hours. No staff shifts
- [x] B15 Automatic WhatsApp reminders unchanged

## Rules

- [x] Cash at the desk only. No online or automatic payments
- [x] No data deleted. Migrations listed in the report
- [x] Tests for each feature

## Notes

- Finding 8: refusing "Send again" for a message of an earlier day is a rule in the database, but no test can prove it. No role may
  write old messages, and none exist.
- Finding 40 and all WhatsApp work: tested with a fake Meta only.
- The 50 questions to the real AI were asked in part A (47 right) and not again.

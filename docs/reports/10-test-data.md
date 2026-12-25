# Task 10: Tests independent of demo data

## 1. Summary

- All eight failures from report 09 are fixed and passed in both full runs. One other browser test now fails on every
  run, also because of test data (section 6).
- One of them came from a **real app bug**: deleting a member who has a login failed, and removed only the login. It is
  fixed, with your approval.
- No database changes and no commits. No test was deleted, skipped or loosened.

## 2. The app bug

- **What happened:** the owner tapped delete and saw "Sign-in is not available right now". The member stayed, could no
  longer sign in, and nothing was in the activity log.
- **Cause:** the app changed the member's record and, before saving, asked Supabase to delete the login. Supabase has to
  change the same record, so it waited. After 15 seconds the app gave up and undid its part. Supabase then deleted the
  login anyway.
- **Demo member 0300 0000001** lost its login on 24 Dec at 21:57 with the same traces, so this bug is the likely cause.
  It is left as it is, as you decided.
- **Fix:** first the whole deletion is tried and undone, so every check has passed. Then the login is deleted, with
  nothing locked. Then the member's details are deleted and logged. If a step fails, the owner can try again.

| Checked with the real Supabase, using my member "Test Erase" | Result |
|---|---|
| Before the fix, two attempts | Both failed after 16 seconds, login gone |
| The second step fails on purpose | The member is still there, login gone |
| Again, with the login already gone (only the log entry fails on purpose) | The deletion step itself works |
| Normal deletion in the running app | Done in 2.6 seconds, login gone |

Three new tests cover the order, every refused person, a failure in each step, and a retry without a login.

## 3. Causes and fixes

| Test | Cause | Fix |
|---|---|---|
| Browser: member lands on their own screens | The demo member has no login | Uses the "Test Browser" member |
| `test_real_sign_in_and_token` | The same | Uses the "Test Browser" owner and member |
| `test_limits_for_the_day_and_the_month` | Real questions in Iron House had used up the test's limit | The limit is what is already used, plus 100 |
| `test_a_new_number_reaches_at_most_250_people_a_day` | Messages from other runs in the last 24 hours counted too | Moves them out of the 24 hours, undone afterwards. Now also expects exactly 246 before |
| `test_users_of_another_gym_are_hidden` | Expected exactly four people, but two were added | Adds a person to each gym. The owner must see everyone in their own gym and nobody else |
| `test_support_access_opens_expires_and_is_logged` | Expected exactly two members, but there are five | Adds a member and compares with what the owner sees. Checks only its own log entries |
| `test_charge_with_a_valid_payment_cannot_be_voided` | The demo fee was paid in full by hand | Makes its own part-paid fee |
| `test_discount_cannot_go_below_what_is_paid` | The same | The same |

**Neighbours:** three other tests in `test_rules.py` that used the demo fee or payment now make their own.

**Login helper:** many API tests sign in as the demo member. My earlier runs lent that member a spare login with a
helper outside the project. It is now in `backend/tests/api/conftest.py`, so your own runs work too. It is undone after
each test.

## 4. Files changed

- **App:** `backend/app/modules/members/router.py`
- **Tests:** `backend/tests/api/conftest.py`, `test_accounts.py`, `test_assistant.py`, `test_members.py`,
  `test_worker_messages.py`, `backend/tests/tenant_isolation/test_isolation.py`, `test_rules.py`,
  `frontend/e2e/roles.spec.ts`
- **Created:** this report

## 5. Two full runs

| | Run 1 | Run 2 |
|---|---|---|
| Backend (260 tests) | 259 passed, 1 skipped | 258 passed, 1 failed, 1 skipped |
| Browser (20 tests) | 20 passed | 19 passed, 1 failed |

- **Skipped:** the test that makes paid AI calls.
- **Backend failure in run 2:** `test_who_owes_a_replacement[owner]`. I ran the suite in four parts side by side, and two
  parts borrowed the same spare login, so the database stopped one. One normal `pytest` run does one test at a time and
  cannot meet this. I ran the whole file again on its own: this test passed, and 19 of 20 in all.
- **The other one in that rerun:** `test_real_time_and_two_at_once` failed because the internet dropped. It had passed in
  both full runs, and passed again when repeated.
- **How they were run:** the backend in four parts, the browser tests one at a time. An earlier backend start was stopped,
  because its parts blocked each other. Tests that change the same people now stay in the same part.
- **Connections:** at most 12 of 15 were seen on this PC, your app included. They were not counted during every run.

## 6. Still failing or unreliable

**Update, Task 11: the three tests below were fixed. See report 11, sections 4 and 5.**

These are browser tests outside the eight you approved, so I did not change them. None is an app bug.

- **Fails on every run now:** "owner changes plans, team and rules, and gives a discount" renews the same "Test Member" by
  one more month each time. The next month would start on 23 Jan 2028, and the app refuses a start more than a year ahead.
  It should make its own member.
- **Fail when three browser tests run at once,** which is the normal setting: "owner's numbers open lists that match"
  (another test adds a member while it counts) and "coach and member agree on a new time" (another test cancels bookings of
  the same member). Until they are fixed, run `npx playwright test --workers=1` in `frontend`.

## 7. Test data left in the database

Most backend tests are undone. These are really saved, only in the test gyms. **Iron House and Lahore Fitness had the same
number of records before and after run 2.** The numbers include all earlier runs.

| Gym | Members now | Added by run 2 |
|---|---|---|
| Test Browser | 43 (36 active) | 4 members, 20 sessions, 3 bookings, 1 plan |
| Test Messages | 2,035, all archived | 109 members, 1 session and booking, 2 messages |
| Made-up gyms "Test Gym ..." | Most of the 21 gyms | 1 gym |

- There are 68 logins in Supabase, 2 more than before run 2. They include the 24 spare ones.
- "Test Erase" is deleted: its details and login are gone, and an empty "Deleted member" record stays, as for any member.

## 8. Suggestions (not implemented)

- Fix the three browser tests in section 6.
- Remove old test members and gyms, after you have seen the list.

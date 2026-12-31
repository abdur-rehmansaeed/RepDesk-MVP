# Task 20: edge case fixes, check-in and owner analytics, final report

31 December 2026, branch `staging`. Nothing is committed. Details of part A: [20-edge-case-fixes.md](20-edge-case-fixes.md).

## 1. Summary

Automatic gym invoices are off. Of findings 1 to 40, 39 are fixed and 34 stays as it is, by decision. Check-in and the owner's
analytics are built. Two proofs are missing: a real Meta account, and "Send again" for a message of an earlier day.

## 2. Findings 1 to 40

"API" is a test with real requests, "browser" a test in Edge, "unit" a test without a database.

| No. | Status | Proof |
|---|---|---|
| Invoices by hand | Done | API: `test_the_worker_creates_no_invoices`, `test_an_invoice_is_created_by_hand_once_a_month` |
| 1 | Done | API: `test_no_connection_waits_for_the_ai` |
| 2 | Done | API: `test_a_day_in_a_planned_freeze_cannot_be_booked` |
| 3 | Done | API: `test_debt_of_archived_members_is_shown_apart`. Browser: "archiving names the debt" |
| 4 | Done | API: `test_two_people_at_once` |
| 5 | Done | API: `test_a_cancelled_membership_takes_its_freeze_with_it` |
| 6 | Done | API: `test_an_owner_or_staff_member_who_coaches_finishes_their_sessions` |
| 7 | Done | API: `test_reminders_after_messages_stop_are_refused` |
| 8 | Done, one part not proved | API: `test_only_some_failed_messages_can_go_again`. The refusal on a later day has no test |
| 9 | Done | API: `test_a_newer_request_replaces_the_one_that_waits` |
| 10 | Done | API: `test_the_desk_moves_members_of_a_coach_who_left`. Browser: "a coach who stops" |
| 11 | Done | API: `test_the_same_fee_sent_twice_is_added_once`. Browser: "pressing again after a lost answer" |
| 12 | Done | Browser: "a new password stays on screen" |
| 13 | Done | API: `test_hours_that_touch_count_as_one` |
| 14 | Done | API: `test_turning_access_off_can_also_stop_the_bookings`. Browser: "a coach who stops" |
| 15 | Done | Browser: "someone whose access is off can log out" |
| 16 | Done | Browser: "a search waits until typing stops" |
| 17, 18 | Done | API: `test_urdu_digits_and_impossible_values` |
| 19 | Done | Unit: `test_join_dates_have_limits` |
| 20 | Done | API: `test_a_broken_link_gets_a_plain_answer`. Browser: "a broken join link" |
| 21 | Done | Browser: "long words do not push the page sideways" |
| 22 | Done | API: `test_a_question_has_a_time_limit`. Unit: time limit in `api.test.ts` |
| 23 | Done | Browser: "Today and Fees move on at midnight", with a made-up clock |
| 24 | Done | Browser: "the poster says when its address works only on this computer" |
| 25 | Done | API: `test_a_new_chat_is_still_there_after_a_reload` |
| 26 | Done | API: `test_reports.py` compares both screens |
| 27 | Done | API: `test_an_archived_plan_can_be_replaced_while_approving` |
| 28 | Done | API: `test_only_some_failed_messages_can_go_again` counts no test message |
| 29 | Done | API: `test_the_superadmin_corrects_the_owners_email`, `test_a_reopened_invoice_keeps_its_note`. Browser: superadmin test, due in 7 days |
| 30 | Done | API: `test_two_people_at_once` |
| 31 | Done | API: `test_a_member_withdraws_an_unpaid_request`. Browser: the same |
| 32 | Done | API: `test_undo_until_a_record_is_used` |
| 33 | Done | API: `test_a_retry_after_a_lost_answer_gives_no_password` |
| 34 | Unchanged, by decision | |
| 35 | Done | API and browser: "the member file is a real Excel file" |
| 36 | Done | API: `test_an_old_form_does_not_overwrite_a_newer_change`. Browser: "ticking consent" |
| 37 | Done | API: `test_common_ways_to_stop`, `test_other_words_do_not_stop` |
| 38 | Done | API: `test_days_between_two_memberships_cannot_be_booked` |
| 39 | Done | API: `test_a_freeze_first_says_how_many_sessions_it_cancels`. Browser: the same |
| 40 | Done, with a fake Meta only | API: `test_the_worker_asks_meta_about_waiting_templates` |

## 3. Part B

Proof: `test_check_ins.py` (13 tests), `test_gym_analytics.py` (tests with made-up January 2020 data) and
`check-in.spec.ts` (4 browser tests).

| Item | Status |
|---|---|
| B1 One tap for owner and desk staff, after finding the member | Done |
| B2 Undo on the same day, stays on record | Done |
| B3 Optional exercise type, "Not recorded" | Done |
| B4 No check-out | Done |
| B5 Red warning, "Check in anyway", name recorded | Done. The browser test for "expired" uses a made-up answer, the API test a real member |
| B6 "Already checked in at" and the time | Done |
| B7 Lost and returned | Done |
| B8 Owner-only page, Pakistan time, chosen period | Done |
| B9 Busiest and quietest hours and days | Done |
| B10 Bookings and coach time used | Done |
| B11 Cash trend | Done |
| B12 New, renewed, lost, returned | Done |
| B13 Membership and exercise types | Done |
| B14 Plan coaches' hours, no staff shifts | Done |
| B15 WhatsApp reminders unchanged | Done, in practice mode |

## 4. Database

Applied: 0034 invoices_by_hand, 0035 freezes_and_coaching, 0036 messages_and_members, 0037 check_ins. None deletes data. The
Supabase tool says the database is up to date.

## 5. Tests

| Tests | Result |
|---|---|
| Backend | 354 passed. In the side-by-side run 351 passed and 2 failed; both passed alone. 1 new unit test was added after it |
| Browser, in Edge at phone width | 48 passed. In the full run 41 of 45 passed. 4 tests were corrected and passed again, and 3 are new |
| Frontend units | 14 passed |
| ruff, tsc, eslint, production build | Clean |
| 50 questions to the real AI | Not run again. 47 right in part A |

- `test_member_sees_only_their_own_page` clashed with a part that ran beside it.
- `test_100_people_at_once_get_one_booking` waited over 120 seconds for one of its 4 connections. Alone it takes 101 seconds,
  so it can fail again on a slow line.
- Four browser tests found two "More" buttons, because staff now have one in the bottom bar.

Not tested: a real Meta account, a real phone, Safari, Firefox, Excel itself, a real midnight, and a gym with months of check-ins.

## 6. Choices to know about

- The red warning also shows for members without a membership, or whose membership has not started.
- On phones, Schedule and Messages moved under **More** to make room for Check-in.
- Analytics count arrivals. Coach time uses today's weekly hours, because older ones are not kept.
- Changing the grace days also changes the lost and returned numbers of the past.
- The assistant does not know about check-ins.

## 7. Risks

- Nothing reminds the superadmin to create the monthly invoices.
- `WEB_URL` is still `localhost`, so posters must not be printed.
- The tests left more "Test ..." records in the test gyms.
- The API's automatic reload uses most of one processor core on this PC (4,460 seconds in 94 minutes). Probably it keeps looking
  through all files in `backend`, also `.venv`.

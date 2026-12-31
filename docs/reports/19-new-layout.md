# Task 19: New layout, dark mode and account settings, final report

30 Dec 2026. Branch `staging`. Nothing is committed.

## 1. Summary

Every signed-in screen has the black side menu, the top bar with the page name, the moon or sun button and the
account menu. Yellow replaces teal. Dark mode works on all screens, sign-in pages included. Everyone has an
Account settings page. The owner's Today page has four numbers, a 14-day cash chart and
"Needs action" beside it.

After the owner of RepDesk answered the open questions, two things were added:

- Owners, staff, coaches and the superadmin can save a contact number. It is for calls only, not for signing in. The gym's
  owner sees all numbers under Settings > Staff and coaches. Desk staff see only the coaches' numbers, on the Schedule
  page after choosing a coach. Coaches and members see nobody else's.
- Members see their name and phone number locked, with a note to ask the desk. The name shown is the one in the
  gym's member record. Before this, a correction by the desk did not reach the name on the member's login.

## 2. Root cause

Not a bug.

## 3. Files created or changed

| File | Change |
|---|---|
| `frontend/app/globals.css` | All colours, light and dark, in one place |
| `frontend/lib/theme.ts` (new), `app/layout.tsx` | Remembers dark mode on the device and sets it before the page is drawn |
| `frontend/components/shell.tsx` | Side menu, top bar, theme button, account menu |
| `frontend/components/ui.tsx` | Cards, yellow buttons and tabs, colour names |
| `frontend/components/settings/account.tsx`, `password.tsx` (new), `app/[gym]/account`, `app/admin/account` (new) | Account settings |
| `frontend/components/cash-chart.tsx` (new), `app/[gym]/dashboard/page.tsx` | Today page and chart |
| `frontend/components/members/new.tsx` (new) | The "New member" form, moved out of the Members page so Today can use it |
| `frontend/lib/session.ts`, `format.ts`, `types.ts`, `components/account.tsx`, `icons.tsx` | Support for the above |
| About 20 other screens | Colour names instead of fixed colours, cards instead of lines |
| `backend/app/modules/accounts/router.py` | `PUT /auth/me` changes your own name and contact number, and refuses members |
| `supabase/migrations/0033_contact_phone.sql` (new), `backend/app/modules/gyms/staff.py`, `frontend/components/settings/team.tsx`, `app/[gym]/schedule/page.tsx` | The contact number, and showing it to the owner and desk staff |
| `backend/app/modules/reports/router.py` | 14 days of cash, inside the owner-only `money` part |
| `backend/tests/api/test_accounts.py`, `test_reports.py`, `test_access.py`, `tenant_isolation/test_rules.py` | New tests |
| `frontend/e2e/layout.spec.ts` (new), `superadmin.spec.ts`, `schedule.spec.ts`, `lib/*.test.ts` | New and adjusted tests |
| `docs/architecture.md`, `decisions.md`, `guides.md`, `schema.md` | Updated |

## 4. Database changes and migrations

Migration 0033 was approved and applied to the development project: one new empty column, `users.contact_phone`. No
existing row was changed or deleted. The browser tests added their usual "Test ..." records and one test gym.

## 5. Tests

| Check | Result |
|---|---|
| Backend, all 287 tests, before desk staff got the coaches' numbers | 285 passed, 1 failed, 1 skipped (paid AI questions) |
| Backend after that change: accounts, setup, access and training tests, 2 of them new | All passed. The full suite was not run again |
| Browser tests, 30, in Edge, after that change | All passed |
| Unit tests, types, lint, ruff, production build | Passed |
| Text contrast and page width on 27 screens and 16 tabs, menus and dialogs, light and dark, phone and computer, before the last change | No text below 4.5:1 (3:1 for large text), nothing too wide |

- The failing test is `test_demo_data_covers_every_gym_table`. It expects old audit entries, which are deleted after
  24 hours. It also failed before this task.
- Not run: a real phone, Safari and Firefox, and the 6-digit code page in dark mode.

## 6. How to test

1. **Everyone:** on `/login`, tap the moon. Sign in: it stays dark, also after a reload. Tap your initials, open
   Account settings, then Log out.
2. **Owner:** open Today. Check the date, two buttons, four numbers, the chart and "Needs action". Point at or tap a bar.
3. **Staff:** open Today. No cash numbers and no chart. In Account settings, save a contact number. As the owner, find it
   under Settings > Staff and coaches.
4. **Coach:** Account settings shows your email, which cannot be edited. Save a contact number. As staff,
   open Schedule and choose this coach: the number is under the coach's name.
5. **Member:** Account settings shows your name and phone number, both locked.
6. **Superadmin:** Gyms and Analytics have the same layout, and the account button works.

## 7. Not done, issues and risks

- A coach's public name stays as the owner set it. The page says so.
- Only Pakistani mobile numbers are accepted as a contact number, not landlines.
- An owner or desk staff member who also has a coach profile is a coach on the Schedule page, so desk staff see that number too.
- A gym with a wrong poster link shows a technical message on the join page ("String should match pattern"). It
  was there before and was not changed.

## 8. Next steps

No restart, install or setting is needed. Refresh the browser, test, then commit.

## 9. Suggestions, not implemented

- Correct the join page's message for a wrong link.
- Make `test_demo_data_covers_every_gym_table` ignore the audit log.

## 10. Questions, answered on 30 Dec 2026

1. The phone number of owners, staff and coaches is for contact only.
2. Members cannot change their name.
3. The four numbers, the main buttons, the staff's Today page, the phone's bottom bar and dark mode per device stay as built.
4. Desk staff see the coaches' contact numbers, not those of other staff.

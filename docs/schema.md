# Database schema

Created in Task 03, extended in Task 04. The SQL in `supabase/migrations/` is the full definition; this explains it.
Applied migrations are never edited. A change goes in a new file.

## Conventions

- Every gym table has `gym_id`. Links between gym tables use `gym_id` plus the id, so a record can
  never point to another gym. Tables tied to a location also have `branch_id`.
- Money is whole rupees, stored as integers. Phone numbers use the `+92...` format.
- Times are stored in UTC. "Today" means the date in Asia/Karachi.
- Helper functions are in the private `app` schema.

## Tables

| Area | Tables |
|---|---|
| Tenancy | `gyms` `branches` `gym_settings` `gym_accounts` `saas_invoices` |
| People | `users` `gym_users` `members` `coaches` `password_setup_links` |
| Fees | `plans` `memberships` `freezes` `charges` `payments` `payment_allocations` |
| Import | `import_batches` `import_rows` |
| WhatsApp | `meta_apps` `whatsapp_accounts` `message_templates` `reminder_rules` `outbox` `inbound_messages` `message_events` |
| Signup | `signup_links` `signup_requests` |
| Check-in | `check_ins` |
| Schedule | `coach_availability` `coach_time_off` `trainer_assignments` `training_requests` `booking_series` `sessions` `session_changes` |
| Assistant | `documents` `chunks` `chat_threads` `chat_messages` |
| Audit | `audit_log` |
| Limits | `rate_limits` |

Two views, used by every list and total: `open_charges` (what is owed on each charge) and `member_overview`
(one row per member with status, expiry and dues).

## Main relationships

- **People:** `users` is one login across all gyms. `gym_users` gives it one role in a gym. `members`
  and `coaches` are the gym's own records and can exist without a login. An owner or staff member can
  also have a `coaches` record.
- **Fees:** a member has `memberships` on a plan. `charges` are money owed, `payments` are cash
  received, and `payment_allocations` says which payment paid which charge.
- **Schedule:** a `trainer_assignment` or `booking_series` creates dated `sessions`.
- **Training approval:** a `training_request` is for one member and one coach. Its fee is the `charge` that
  points to it. New bookings and sessions point to the approved request they use. Older ones, and those in
  gyms that include training, have none.
- **Messages:** `outbox` holds messages to send, and `message_events` their delivery status.

## Worked out, not stored

- **Balance:** charges, minus discounts, minus payments. Voided charges and payments do not count.
- **Membership status:** worked out from dates, so it changes at midnight Pakistan time. Expiring means
  the last 7 days before expiry. Grace is `gym_settings.grace_days` after expiry (3 by default).

## Rules the database enforces

**Gyms**
- The slug is made from the gym name. A taken or reserved one gets a number (`iron-house-2`). It never
  changes. Reserved words are in `app.reserved_slugs()`.

**Fees**
- A payment can only be voided, once, with a reason. It cannot be edited or deleted.
- A charge's amount and member never change and it cannot be deleted. It can be voided only when no
  valid payment is allocated to it.
- A payment and the charge it pays belong to the same member. Allocations cannot exceed the payment, or
  the charge after discount. They cannot be edited or deleted.
- Only the owner can discount, and never below what is already paid.
- Only the owner, or the superadmin with support access, can void.
- A member's memberships cannot overlap unless cancelled. The check can be deferred to the end of a
  transaction, for a freeze that also moves a later renewal.
- Receipt numbers are given by the database, per gym.

**Schedule**
- A coach or a member cannot have two overlapping sessions in a gym. Cancelled sessions do not count.
- `completed` only means the time has passed. `conducted_at` means the coach confirmed the session took place.
  Only its own coach can set it, once the session has ended, and never on a cancelled session.
- `missed_at` follows the same rules as `conducted_at`, and a session can have only one of them.
- Moving, cancelling or changing the coach of a session works only through functions. The API role cannot update
  the table. Every change and request is kept in `session_changes`, with the note, the person and their role.
- Coach and member ask each other for a new time. The desk changes it at once. For someone without a login, the
  desk answers. A request ends at the cut-off before the old or the new time, whichever is first.
- A member can reschedule a coming session once, counted when the coach accepts. The cut-off binds coach and member.
- A missed session can be rescheduled once in total. That adds a session whose `rescheduled_from` points to it.
- When the coach or gym cancels, `sessions.replacement` becomes `owed` until `replacement_until`, or `lost` if no
  free time is left. When the member cancels it is `none`. Freezes and ended daily slots owe nothing.
- The owner can move a member to another coach. Staff can too, if the old coach is not working. The approval, bookings, daily slots, coming sessions and owed
  replacements move together, without a fee.
- The new day is within the approved month, or within the booking's dates if it has no approval, or within 30
  days for a daily slot. It is never past the membership plus grace, in a gap between memberships, or on a frozen day,
  also when the freeze is only planned. `app.day_problem` decides this. A cancelled membership's freezes do not count.
- Working hours that touch count as one block.
- Where training has a separate fee, a new booking or session needs an approved request for the same member and
  coach that covers its dates and is fully paid. The fee mode is read from `gym_settings`, not from the caller.
- Only the owner can approve or reject. Approval needs full payment after any discount. The month starts that
  day, or the day after the month already approved with that coach.
- No new request for a coach while a month with them is approved, except in its last 7 days.
- There is one open request per member and coach. After a paid request is rejected, no new one can be made for
  that coach, but the owner can still approve the old one.
- Rejecting removes the fee only if nothing was paid.
- The member can withdraw an open request while nothing is paid. Its fee is voided and its status becomes `withdrawn`.
- A session booked under an approval can move only inside that month. A cancelled session
  cannot be booked again. Only the system adds daily slots.

**Check-ins**
- A check-in can get an exercise type or be undone on its own day only, in Pakistan time. An undone one never changes again.
- It cannot be deleted. Who checked in and who undid it are set by the database.
- `despite` holds the member's status when someone pressed "Check in anyway". It is empty if the membership was running.

**Import**
- `app.undo_import(gym, batch)` voids the imported payments and charges, cancels the memberships and
  archives the members. It is refused if any were edited, or if those members have newer payments,
  charges or memberships.
- An import must insert its records without updating them afterwards, or undo sees them as edited.

**Messages**
- `app.can_send_again` decides whether a failed message can go again: made today in Pakistan, not a test, and the person
  has not stopped messages.
- A join request with the same name and number as a waiting one replaces it (`app.submit_signup`).

**Audit log**
- Entries cannot be changed. The person and time are set by the database.
- Entries older than 24 hours are deleted every hour by `app.delete_old_audit_entries()`, which only the database's own
  scheduler (`pg_cron`) runs. No other delete is possible.

## Added in Task 04

| Migration | What it adds |
|---|---|
| 0012 sign_in | Finding a person from their login, temporary passwords, who may reset whom, attempt limits |
| 0013 billing | `gym_accounts` (fee, due day, AI limit) and invoices by the worker (ended by 0034) |
| 0014 calendar, 0015 gym_setup | Pakistan-time dates; owner setup |
| 0016 members_fees | The two views, freezes that end early, removing a member's personal details |
| 0017 whatsapp | Sending, delivery status, incoming messages, opt-out |
| 0018 signup | The public form, through functions only |
| 0019 booking, 0024 booking_fee_fix | Free and busy times without names, training fees, assigned slots |
| 0020 dashboards | Totals per gym for the superadmin, without names |
| 0021 assistant, 0022 vector_access | Embeddings (768 numbers), search index, monthly use |
| 0023 faster_overview | The two views, fast enough for 2,000 members |
| 0025 conducted_sessions | `sessions.conducted_at`, set only through `app.mark_conducted` |
| 0026 training_approval | `training_requests`, its functions, and the checks on new bookings and sessions |
| 0027 missed_sessions | `sessions.missed_at` and `rescheduled_from`, set only through functions |
| 0028 reschedule_cancel | `session_changes`, owed replacements, requests between coach and member, change of coach |
| 0029 fee_and_hours | One fee per approved month, weekly hours only through the own coach profile, one old booking approved |
| 0030 audit_cleanup, 0031 audit_schedule | Audit log entries are deleted after 24 hours, by an hourly job in the database |
| 0032 timestamps | `charges.discounted_at`, set by the database; when training requests and requests for a new time were answered |
| 0033 contact_phone | `users.contact_phone`: a number to call an owner, staff member or coach on. Not a login, not unique |
| 0034 invoices_by_hand | The worker can no longer create invoices. Existing ones stay |
| 0035 freezes_and_coaching | One rule for the days a member can train, touching hours, `withdrawn` requests, owner and staff who coach, moving members away from a coach who left |
| 0036 messages_and_members | Newer join requests, `app.can_send_again`, tests left out of failed counts, the worker saves Meta's answer about templates, `app.change_owner_email`, undo names the members in the way |
| 0037 check_ins | The table `check_ins` with its rules |

`password_setup_links` is no longer used: there are no links.

Some actions need more than the person's own access, such as checking a coach's busy times. These are
functions in the `app` schema. Each one checks who is asking.

## Access

The API connects as `repdesk_api`, which cannot bypass Row Level Security (RLS). In each transaction it
says who the user is and which gym they are in (`backend/app/core/db.py`). The database looks up their
role itself, so a wrong gym or a suspended gym gives no access.

R = read, A = add, E = edit, D = delete, – = none. **S** = superadmin, only while support access is open.

| Table | Superadmin | Owner | Staff | Coach | Member |
|---|---|---|---|---|---|
| gyms | R A E | R, E profile | R | R | R |
| branches | R A E | R | R | R | R |
| gym_settings | R A E | R E | R | R | R |
| saas_invoices | R A E | – | – | – | – |
| users | R A E, members only with S (R) | R A | R A | Self R E | Self R E |
| gym_users | R A E | R; A E staff, coach, member | R; A member | Self R | Self R |
| members | S: R A E | R A E | R A E | R own clients | R self |
| coaches | R | R A E | R | R self | R |
| password_setup_links | – | R A | R A | – | – |
| plans | S: R A | R A E | R | R | R |
| memberships | S: R A E | R A E | R A E | – | R own |
| freezes | – | R A E | R A E | – | R own |
| charges | S: R A, void | R A, discount, void | R A | – | R own |
| payments | S: R A, void | R A, void | R A | – | R own |
| payment_allocations | S: R A | R A | R A | – | R own |
| import_batches, import_rows | S: R A E | R, confirm batch | – | – | – |
| meta_apps, whatsapp_accounts | R A E | – | – | – | – |
| message_templates | R A E | R | R | – | – |
| reminder_rules | R | R A E D | R | – | – |
| outbox, message_events | – | R | R | – | – |
| inbound_messages | – | – | – | – | – |
| signup_links | R | R A E | R | – | – |
| signup_requests | – | R E | R E | – | – |
| coach_availability | – | R; A E D own profile | R; A E D own profile | R; A E D own | R |
| coach_time_off | – | R A E D | R A E D | R; A E D own | R |
| check_ins | – | R A, exercise type, undo | R A, exercise type, undo | – | – |
| trainer_assignments | – | R A E | R A E | R own | R own |
| training_requests | – | Functions only: see all, request, approve, reject | Functions only: see all, request | Functions only: see own, no amounts | Functions only: see own, request, withdraw |
| booking_series | – | R A E | R A E | R A E own clients | R A own, cancel |
| sessions | – | R A; functions: reschedule, cancel, change coach | R A; functions: reschedule, cancel, change coach if the coach is not working | R A own clients; functions: ask, answer, cancel | R A own; functions: ask, answer, cancel |
| session_changes | – | Functions only: see all | Functions only: see all | Functions only: see own | Functions only: see own |
| documents, chunks | – | R A E D | – | – | R |
| chat_threads, chat_messages | – | R A own | – | – | R A own |
| audit_log | R A | R own gym, A | A | A | A |

- **Superadmin flag:** nobody can set or change `is_superadmin` through the API.
- **Sign-in details:** only the superadmin can change a user's email, phone or login link.
- **Linking logins:** a gym can add only a new login. Linking one that already belongs to another gym
  will need its own function.
- **Support access:** set by the superadmin in `gyms.support_access_until`. It ends by itself at that
  time. Opening or closing it writes to the gym's audit log, which the owner can read for 24 hours.
- **Revenue:** staff can read payments, so the API must keep revenue totals from them.
- **Browser roles:** `anon` and `authenticated` have no access to any table.

- **Worker:** connects as `repdesk_worker`. It reads all gyms, but can only change messages, the status of
  message templates, documents' search data, sessions and signup status.

## Demo data

`supabase/seed.sql` adds a superadmin and two gyms, Iron House and Lahore Fitness. Everything is fake,
and there are no logins or passwords. Do not apply it to production.

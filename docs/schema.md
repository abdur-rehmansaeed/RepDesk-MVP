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
| Schedule | `coach_availability` `coach_time_off` `trainer_assignments` `booking_series` `sessions` |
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

**Import**
- `app.undo_import(gym, batch)` voids the imported payments and charges, cancels the memberships and
  archives the members. It is refused if any were edited, or if those members have newer payments,
  charges or memberships.
- An import must insert its records without updating them afterwards, or undo sees them as edited.

**Audit log**
- Entries cannot be changed or deleted. The person and time are set by the database.

## Added in Task 04

| Migration | What it adds |
|---|---|
| 0012 sign_in | Finding a person from their login, temporary passwords, who may reset whom, attempt limits |
| 0013 billing | `gym_accounts` (fee, due day, AI limit) and invoices by the worker |
| 0014 calendar, 0015 gym_setup | Pakistan-time dates; owner setup |
| 0016 members_fees | The two views, freezes that end early, removing a member's personal details |
| 0017 whatsapp | Sending, delivery status, incoming messages, opt-out |
| 0018 signup | The public form, through functions only |
| 0019 booking, 0024 booking_fee_fix | Free and busy times without names, training fees, assigned slots |
| 0020 dashboards | Totals per gym for the superadmin, without names |
| 0021 assistant, 0022 vector_access | Embeddings (768 numbers), search index, monthly use |
| 0023 faster_overview | The two views, fast enough for 2,000 members |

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
| coach_availability, coach_time_off | – | R A E D | R A E D | R; A E D own | R |
| trainer_assignments | – | R A E | R A E | R own | R own |
| booking_series, sessions | – | R A E | R A E | R A E own clients | R A own, cancel |
| documents, chunks | – | R A E D | – | – | R |
| chat_threads, chat_messages | – | R A own | – | – | R A own |
| audit_log | R A | R own gym, A | A | A | A |

- **Superadmin flag:** nobody can set or change `is_superadmin` through the API.
- **Sign-in details:** only the superadmin can change a user's email, phone or login link.
- **Linking logins:** a gym can add only a new login. Linking one that already belongs to another gym
  will need its own function.
- **Support access:** set by the superadmin in `gyms.support_access_until`. It ends by itself at that
  time. Opening or closing it writes to the gym's audit log, which the owner can read.
- **Revenue:** staff can read payments, so the API must keep revenue totals from them.
- **Browser roles:** `anon` and `authenticated` have no access to any table.

- **Worker:** connects as `repdesk_worker`. It reads all gyms, but can only change messages, documents' search
  data, sessions, invoices and signup status.

## Demo data

`supabase/seed.sql` adds a superadmin and two gyms, Iron House and Lahore Fitness. Everything is fake,
and there are no logins or passwords. Do not apply it to production.

# Stage 8: WhatsApp

**Built:** the superadmin connects each gym's own number (secrets are encrypted and never shown again), checks
it, replaces the token, sends a test and disconnects. Templates are created on connecting. Owners manage
reminder rules, staff see every message, resend failed ones and send one reminder a day to a member. The
worker finds due reminders, sends, retries after 1, 5 and 30 minutes, and cancels reminders that no longer
apply. Incoming messages: STOP, START, "MY DETAILS" from the counter QR, and one automatic reply a day.
Migration `0017_whatsapp.sql`.

**Fake:** everything runs in practice mode (`WHATSAPP_MODE=fake`). Nothing reaches a phone.
**Untested:** the real Meta code follows Meta's documentation (Graph API v26.0). Its handling of answers and
errors is tested with made-up replies. It was never run against Meta.

**Verified by running:** 22 new tests (secrets, signatures, statuses out of order, consent, two gyms, reminders
sent once, renewal and freeze cancelling them, retries, bad token, 250 people a day), 128 other backend tests (corrected later: 7 test files were
skipped by mistake in that run, see the Stage 9 report),
10 browser tests at phone width, and the worker itself for 25 seconds.

**Exit condition:** met in practice mode only. A real number is needed for the rest.

**Notes:**
- For imported members the owner says at confirmation whether they agreed to messages.
- Payments took a stronger lock on the member than needed and could wait for the worker. Fixed.
- The first worker run cancelled two old waiting receipts of the demo gyms, because those members never agreed
  to messages. Nothing was deleted.
- `API_URL` is a new optional setting: the public address shown as the webhook. Meta needs it to be https.

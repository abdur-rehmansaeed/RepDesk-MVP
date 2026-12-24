# Stage 3: Superadmin: gyms, owners and billing

**Built:** gym list and gym page for the superadmin: create a gym with its owner, suspend and reactivate,
monthly fee, invoices, support access and owner password reset. Migrations `0013_billing` and
`0014_calendar`, and the `repdesk_worker` role. The worker now creates each month's invoices.

**Verified by running:**
- 7 API tests, including: a failed gym creation leaves nothing behind, suspension blocks access at once,
  support access is logged, and a second run of the invoice job adds nothing.
- In a browser at phone width: the superadmin sets up an authenticator code, creates a gym, the new owner
  is forced to choose a password, and suspending the gym locks the owner out until it is reactivated.

**Exit condition:** met. A gym and its owner are created without touching the database.

**Notes:** a gym's first invoice is for the month after it was created. Suspended gyms get no new invoices.
The browser test removes the authenticator it adds, and skips itself once the superadmin has a real one.

# Stage 14: Hardening

**Built:** a security review by a separate reviewer, a load test with 2,000 members, fixes for both, browser
security headers and [user guides](../guides.md). Migrations `0023_faster_overview.sql` and
`0024_booking_fee_fix.sql`.

## Security review

No way was found to read or change another gym's data. Found and fixed:

| Problem | Fix |
|---|---|
| A member could cancel a training booking that starts soon, keep that session and lose the fee | The fee stays while any session of the booking stands. Tested |
| Very large requests were read before the login was checked | Refused above 11 MB. Tested |
| A small PDF made to be slow could keep the server busy | Reading stops at the text limit or after 15 seconds, and holds no database connection. Tested |
| Document changes cost AI money without a limit | 100 a day for each gym |
| Coaches could learn that a client has unpaid fees | They see "Please ask at the desk" |
| Worker logs could contain what someone typed | Database errors are logged by code only |
| No browser security headers | Added. API documentation pages are off outside development |

**Still open:** someone can guess passwords directly at Supabase with the public key, past our own limits.
Supabase's own limit still applies, and the superadmin also needs a code. See "What I need to do" in the final
report. One single very slow PDF page can still take longer than 15 seconds.

## Load test

A gym named "Test Load" with 2,000 members, memberships and fees, from this PC to Supabase.

- **Before:** the member list did not answer within 60 seconds. **After:** the dashboard takes 1.5 s and other screens about 1 s. One cash report took 2.4 s.
- The results for four existing gyms were compared before and after, and are identical.
- 10 people at once: middle 1.3 s, 95% within 3.6 s. 25 at once: middle 2.7 s, 95% within 4.0 s.
- About 0.1 to 0.2 s of every database query is the distance from this PC. The database plan allows 15 connections.

**Exit condition:** partly met. The backup drill, terms and privacy notice, hosting and pilot fixes come later, as
decided. A new empty database was not tried, because that needs a second Supabase project.

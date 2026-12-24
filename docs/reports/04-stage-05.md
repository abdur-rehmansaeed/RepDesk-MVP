# Stage 5: Members and portal

**Built:** member list with search and filters, member page, new member with a login, edit, archive, CSV
export, privacy deletion, the member's own page, and view-only support access. Status and dues come from
one database view, `member_overview`, so every list and number agrees.

**Verified by running:** 10 API tests, including the status on each day around expiry, search with special
characters, two gyms, phone changes moving the login, and deletion keeping the payments. Browser tests at
phone width for desk and member.

**Exit condition:** met. Staff add a member, and the member signs in and sees only their own record.

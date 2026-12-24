# Stage 7: Import

**Built:** the superadmin uploads a gym's Excel or CSV file (or our template), matches the columns, sees every
problem before anything is saved, fixes, skips or keeps rows, imports, and can undo. The owner reviews the
members and totals and confirms. Needs open support access. No migration was needed.

**Verified by running:** 20 tests covering dates (unclear ones are flagged, never guessed), amounts,
duplicates, matching totals, no messages sent, undo and its limits, wrong files, two gyms, and 1,000 rows
uploaded, checked and imported in under a minute. The browser test does the whole flow at phone width.

**Exit condition:** partly met. Totals match on made-up files. No real gym's file was available to try.

**Notes:**
- Past payments get receipt numbers but are left out of daily cash.
- A missing start date is counted back from the expiry date using the plan's length.
- Undo is refused once a member was edited or paid, as the scope asks.

# Stage 6: Fees and renewals

**Built:** starting and renewing memberships, part payments, dues, owner discounts, voids, cancelling,
freezes, printable receipts and daily cash. Migration `0016_members_fees`.

**Verified by running:** 28 fee tests: renewal dates under both rules on every edge day, month lengths and
leap years, retries and double taps recording one payment, oldest dues first, discounts, voids, freezes
moving later renewals, daily cash, and another gym's records refused. A browser test covers the desk flow,
including a double click on Save.

**Exit condition:** met. A renewal with part payment gives the right dates, dues and receipt.

**Notes:** each payment locks the member's record, so two desks cannot take the same dues twice. Receipts
show what is still due today, not on the day of payment.

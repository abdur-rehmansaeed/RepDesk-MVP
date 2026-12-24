# Stage 9: QR signup and approval

**Built:** a printable poster and counter QR, the public form at `/join/<code>`, the signup queue, and approval by
staff or the owner. Approving creates the member, membership, payment and receipt together, then the welcome
message. Migration `0018_signup.sql`.

**Exit condition:** met in practice mode, from opening the poster's link to a sent welcome message. No real
phone camera or WhatsApp was used.

**Verified by running:** tests for limits per address and per gym, known phone numbers (the form does not reveal
them), approval by two people at once, discounts (owner only), expiry after 7 days and two gyms.

**Correction to earlier reports:** the test script I used ran only 128 of the then 201 backend tests. Seven files
could not be loaded because two folders had a helper file with the same name, and the script hid the message.
All tests run now, and the script stops if a file cannot be loaded. A plain `pytest` run was never affected.

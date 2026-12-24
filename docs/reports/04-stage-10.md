# Stage 10: Coaches and schedules

**Built:** weekly hours, days off (sessions already booked on them are shown, not cancelled), assigned daily
trainers, a day and week calendar, and the coach's own page with sessions and clients. The worker fills assigned
trainers' slots 30 days ahead. Migration `0019_booking.sql`.

**Exit condition:** met. Coaches see only their own schedule and clients, checked by the API and the database.

**Decided:** the desk makes the first booking for a new client, because coaches see only their own clients.

**Not done:** the assigned trainer is shown under Schedule, not on the member's page.

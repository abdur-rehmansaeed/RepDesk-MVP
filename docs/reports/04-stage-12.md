# Stage 12: Dashboards and analytics

**Built:** the owner's Today page, where every number opens the list behind it; a staff version without income;
cash for a period of up to 31 days; superadmin analytics with members, 24-hour conversations and message
problems per gym, without names. Migration `0020_dashboards.sql`.

**Exit condition:** met. Tests compare every number with the records and with the lists.

**Decided:** a conversation is a message from someone who had not written in the last 24 hours. Analytics cover the
current month.

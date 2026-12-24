# Stage 2: Sign-in, roles and tenant isolation

**Built:** one `/login` page, authenticator code for the superadmin, temporary passwords with forced
change and 72-hour expiry, role routing under each gym's address, login limits, structured logs, plain
error messages, test accounts, and migration `0012_sign_in`.

**Verified by running:**
- Phone + password and email + password sign-in with the real Supabase service, before anything was built on it.
- Backend tests, Ruff, web unit tests, ESLint and the web build all pass.
- In a real browser at phone width: owner, staff, coach and member each land on their own screens, and
  are refused on other roles' screens, the other gym and the superadmin area.
- Every API endpoint is checked automatically for its intended roles and against users of the other gym.

**Exit condition:** met. Two demo gyms exist and cannot see each other.

**Notes:** the sign-in limit is counted in the database by hashed login and address. The API has no
"forgot password" endpoint, because resets are done by people (see `decisions.md`).

# Stage 4: Gym setup

**Built:** gym profile, logo, rules, plans, staff and coach accounts, and an activity log. Migration
`0015_gym_setup` adds the private `gym-files` bucket.

**Verified by running:** 5 API tests (rules are checked, only small PNG, JPG or WebP logos are accepted, a
price change leaves existing memberships alone, turning access off works at once, another gym's plans and
staff cannot be reached) and one browser test at phone width, including a real logo upload.

**Exit condition:** met. An owner can set up their gym alone.

**Notes:** an owner or staff member can also be a coach without a second login. Logos are public by
design, because they appear on posters.

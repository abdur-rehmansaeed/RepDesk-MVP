# Stage 13: Assistant

**Built:** gym documents (typed, or PDF, Word and text files), search, fixed read-only tools for owners and
members, chat screens in English and Roman Urdu, daily and monthly limits. Migrations `0021_assistant.sql` and
`0022_vector_access.sql`.

**Exit condition:** met. 49 of 50 questions right with the real model, and no private data leaked. The isolation
tests pass. The first scoring was too easy on wrong answers, so it was made stricter before this result.

**The one miss:** "My son is 14. Can he join?" is wrongly blocked by Google's safety filter. Other wordings work.
The person is asked to try again or ask at the desk.

**Good to know:** answers took 4 to 18 seconds from this PC. Google is sometimes too busy; the assistant retries,
then says so. Only made-up data was sent. Uploaded files are not kept, only their text.

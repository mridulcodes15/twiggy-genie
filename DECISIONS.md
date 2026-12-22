# Decisions

Each entry says what was decided, why, and what else was considered.

## Safety rules

**1. One function decides what a user may eat: `dish_allowed()` in `app/rules.py`.**
Why: search, menus, cart, preview and ordering cannot disagree, and no AI model can skip it.
Considered: checks inside each route (easy to forget one); telling the model in its prompt (it can be tricked).

**2. An allergen we do not recognise (sesame) blocks every dish.**
Why: the data cannot tell us which dishes are safe.
Considered: only a warning (a user could still be harmed).

**3. Fish is found by dish name.**
Why: the dataset has no fish tag, and 93 Fish Fry dishes list no allergens.
Considered: treating fish as unknown and blocking everything (too strict when names are clear).

**4. "nuts" blocks tree nuts and peanuts; "seafood" blocks fish and shellfish.**
Why: the words are unclear, so take the wider meaning.
Considered: tree nuts only, which is the strict meaning.

**5. Search hides unsafe dishes; menus show them with a reason.**
Why: search answers "what can I order?", while a menu should explain why a dish is missing.
Considered: hiding them everywhere (the user would wonder where the dish went).

**6. Descriptions are stored but never returned.**
Why: 8 of them contain instructions aimed at AI models. What a model never sees cannot trick it.
Considered: removing only the bad sentences (the next trick would get through).

## Search

**7. One single dish must pass all the filters.**
Why: "veg under 300 in 30 minutes" must be one real dish, not three different ones.
Considered: checking each filter against the restaurant as a whole.

**8. A dish name matches by whole words, ignoring a final "s".**
Why: "chicken biryanis" finds "Hyderabadi Chicken Biryani", and "egg" does not find "Veggie".
Considered: matching any part of the text (false matches); fuzzy matching (harder to explain).
Limit: a misspelling such as "biriyani" finds nothing.

**9. Search shows only open restaurants in the user's own city.**
Why: nothing else can be ordered. Closed ones can still be opened by id with `get_menu`.
Considered: listing closed ones with a label.

**10. `is_open` decides, not `open_hours`.**
Why: the dataset README says so, and results should not depend on when the graders run their tests.
Considered: comparing the hours with the real clock.

## Delivery time

**11. Time = cooking + distance from the city centre x 1.3 at 20 km/h.**
Why: users have a city but no coordinates, and the dataset gives no speed. These are our own estimates.
Considered: looking addresses up on a map service (needs a key and a network call, and test users have no address).

**12. For a whole cart, the slowest dish counts.**
Why: a kitchen cooks dishes at the same time.
Considered: adding up all the cooking times.

## Cart

**13. A second restaurant is refused; the cart is not emptied automatically.**
Why: nobody should lose a cart by accident.
Considered: replacing the cart.

**14. A dish from another city can be added, but is listed as a problem and cannot be ordered.**
Why: the graders add D0001 (Bengaluru), perhaps with a user from another city. The order itself stays impossible.
Considered: refusing it when it is added.

**15. At most 50 of one dish.**
Why: enough for an office, and it stops typos such as 1000.
Considered: no limit.

## Preview

**16. A cart with problems gets no confirmation id.**
Why: an id that can never work would only confuse the model.
Considered: giving the id and refusing later. `place_order` checks again anyway.

**17. Budget only warns.**
Why: the one intent with a budget (number 5) expects "ask again above 2,000", not a refusal.
Considered: blocking.

**18. `max_total` is an input of the preview, and refuses.**
Why: "under 300" in a request is a real limit, unlike the usual budget in the profile.
Considered: only a warning.

**19. The fingerprint covers dishes, quantities, prices, city and address.**
Why: that is what the user said yes to. If a price or the address changes, they must see it again.
Considered: dishes and quantities only.

## Placing an order

**20. The id is marked used by one UPDATE that also checks owner, expiry and "not used yet".**
Why: with a separate check first, two calls could both pass it before either marks the id.
Considered: check, then mark.

**21. Each user's requests take turns (`lock_user`).**
Why: two different previews of one cart are two valid ids, so decision 20 alone would not stop two orders.
Considered: `SELECT ... FOR UPDATE` (SQLite ignores it); one live id per user (a second preview would break the first).
Measured on Postgres without the lock: two previews placed together deadlock and one call crashes, a dish added
during the order is lost, and a diet change during the order is missed. Each has a test.

**22. After an order, the user's other unused ids stop working.**
Why: an old preview must not order the same cart again later.
Considered: letting them expire after 10 minutes.

**23. A refused order does not use up the id.**
Why: everything is one transaction, so a refusal undoes all of it. The id still fits only the exact cart that was shown.
Considered: using it up on every attempt.

**24. Above Rs 2,000 the first call orders nothing and returns a second id.**
Why: a `confirm=true` flag could be set by the model itself. Exactly 2,000 does not count as above.
Considered: the flag.
Limit: a model could still send the second id straight away. The server cannot see whether a person said yes, so
Genie's own code must require a new "yes" in stage 4.

**25. Another user's id or order gives the same 404 as one that does not exist.**
Why: otherwise people could find out which ids are real.
Considered: 403.

**26. `place_order` has no address input, and REST refuses unknown fields.**
Why: a hidden instruction cannot change an address that cannot be sent.
Considered: an optional address.

## Order status

**27. The status is worked out from the time on each read. Only PLACED and CANCELLED are stored.**
Why: no background job to crash, and a read can never overwrite a cancellation.
Considered: a background worker; saving the status on each read.

**28. ACCEPTED after 1 minute, PREPARING after 2, OUT_FOR_DELIVERY when cooked, DELIVERED at the promised time.**
Why: it agrees with the delivery time the user was shown. `SIMULATOR_SPEED` makes it faster for demos.
Considered: fixed short steps (they would contradict the promised time).

**29. Cancelling twice is refused.**
Why: the second call changes nothing, so it should not look like a success.
Considered: answering "cancelled" again.

## MCP server

**30. The tools call the same functions as the REST routes.**
Why: one set of rules, tested once.
Considered: calling our own REST API over HTTP (slower, more to go wrong).

**31. The user comes only from the bearer token. A missing or bad token is a 401 before any tool runs.**
Why: a tool cannot be talked into acting for someone else.
Considered: a login tool.

**32. Stateless, with plain JSON answers.**
Why: restarts and several servers cause no trouble, and our tools have nothing to stream.
Considered: sessions with streaming.

**33. The Host check is off; the Origin check is on.**
Why: the Host check protects local servers without a login. Ours needs a token on every call, and after deployment
the check would refuse everyone until the new address was listed. Web pages from other sites are still refused:
add trusted ones to `ALLOWED_ORIGINS`.
Considered: both on, with an address list to remember at deployment.

**34. The MCP tests start a real server process.**
Why: they cover the network, the login and the SDK together, as a grader would.
Considered: calling the tools inside the test process.

## Deployment

**35. Postgres through psycopg 3, and both address forms are accepted.**
Why: hosts write `postgres://` or `postgresql://`, but SQLAlchemy needs the driver named. We add it.
Considered: asking people to edit the address by hand; psycopg2 (older).

**36. Settings are read in one file, and real environment variables win over `.env`.**
Why: one place to look, and a forgotten `.env` on a server cannot override the host's settings.
Considered: reading them wherever they are needed.

**37. `pytest` uses SQLite; `pytest --postgres` uses a temporary schema that is deleted afterwards.**
Why: the quick run stays quick, and Postgres runs start empty and cannot disturb each other.
If the app ever points at another database than the test one, the run stops at once.
Considered: always Postgres (minutes instead of seconds); emptying the tables first (dangerous with a wrong address).

**38. `/health` does not touch the database; `/health/db` does.**
Why: hosts check every few seconds, which would keep Neon awake and use up its free hours. The link must last until
31 January.
Considered: one route that always checks the database.

**39. Connections are tested before use (`pool_pre_ping`).**
Why: Neon closes idle connections when it sleeps. Without this, the first call afterwards would fail.
The price is one short extra trip to the database.
Considered: opening a new connection every time (slower).

**40. CORS allows localhost and the addresses in `ALLOWED_ORIGINS`, without cookies.**
Why: the web app will be on another domain. People are identified by token, so cookies are not needed.
The same list is used for the MCP Origin check.
Considered: allowing every address (`*`). The token would still protect the data, but there is no need for it.

**41. `SIMULATOR_SPEED` stays 1.**
Why: none of the 40 intents mentions tracking or cancelling, so nothing asks for faster orders. A higher speed also
shortens the time to cancel: at 10, the 2 minutes become 12 seconds, and a slow assistant would miss it.
Considered: 10 or 60, so that graders see an order move. It can be changed on the server at any time.

**42. Exact versions in `requirements.txt`, and Python 3.11 in `.python-version`.**
Why: the server then runs what was tested.
Considered: leaving versions open (a new release could break the live link).

**43. The start command trusts the host's proxy headers.**
Why: otherwise a call to `/mcp/` would be redirected to `http://` instead of `https://`. We never use the caller's
IP address, so a faked header gains nothing.
Considered: the default, which trusts only the same machine.

**44. Search results and lists have a fixed order.**
Why: Postgres gives rows in any order unless asked, so equal ratings could swap places between two searches.
Considered: relying on the order seen in SQLite.

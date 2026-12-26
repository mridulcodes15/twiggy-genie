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

**11. Time = cooking + distance from the city centre x 1.3 at 20 km/h.** (Since 66: from the user, if they shared a location. Since 116: at 25 km/h.)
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

**39. Connections are tested before use (`pool_pre_ping`).** (Since 126 there are more rules.)
Why: Neon closes idle connections when it sleeps. Without this, the first call afterwards would fail.
The price is one short extra trip to the database.
Considered: opening a new connection every time (slower).

**40. CORS allows localhost and the addresses in `ALLOWED_ORIGINS`, without cookies.** (Since 128: on a host, not localhost.)
Why: the web app will be on another domain. People are identified by token, so cookies are not needed.
The same list is used for the MCP Origin check.
Considered: allowing every address (`*`). The token would still protect the data, but there is no need for it.

**41. `SIMULATOR_SPEED` stays 1.**
Why: none of the 40 intents mentions tracking or cancelling, so nothing asks for faster orders. A higher speed also
shortens the time to cancel: at 10, the 2 minutes become 12 seconds, and a slow assistant would miss it.
Considered: 10 or 60, so that graders see an order move. It can be changed on the server at any time.

**42. Exact versions in `requirements.txt`, and Python 3.11 in `.python-version`.** (Since 124: 3.12.)
Why: the server then runs what was tested.
Considered: leaving versions open (a new release could break the live link).

**43. The start command trusts the host's proxy headers.** (Since 123: no start command of our own. Vercel's runtime does this too.)
Why: otherwise a call to `/mcp/` would be redirected to `http://` instead of `https://`. The demo
limit does use the caller's IP address, but reads it in its own way that cannot be faked (see 60).
Considered: the default, which trusts only the same machine.

**44. Search results and lists have a fixed order.**
Why: Postgres gives rows in any order unless asked, so equal ratings could swap places between two searches.
Considered: relying on the order seen in SQLite.

## Web app

**45. One page, one hook.** The app is a single Next.js page. All state and actions are in `useGenie.ts`; components only show it.
Why: one place to read and explain, and one place to connect to the backend later.
Considered: Redux or Zustand (another library to explain for one screen), a page per screen (the chat would lose its state).

**46. Plain CSS files instead of a UI library.** Each component has its own CSS module; colours are variables in `globals.css`.
Why: nothing hidden, and the app does not look like a template.
Considered: Tailwind (long class lists are hard to read aloud in an interview), shadcn (recognisable look).

**47. Colours: marigold and brinjal on cream.** Marigold `#F7A81B` is only for things to press and what is happening now. Brinjal `#5A1E48` is the supporting colour. Green, brown and red are kept for food safety.
Why: safety marks must never compete with decoration. Text on marigold is dark ink, because white on it is hard to read.
Considered: red or orange as the accent (common in food apps, and red must mean "not safe" here).

**48. Fonts: Baloo 2 for headings and prices, Anek Latin for text.** Installed with Fontsource.
Why: both come from an Indian type foundry, both have a proper ₹ sign, and Baloo is round and friendly.
Considered: Fraunces and Bricolage Grotesque (seen in many AI-made sites).

**49. A restaurant order desk, not chat bubbles.** Your message is a slip from an order pad, Genie's reply is plain text, the order is a paper ticket and the cart is a torn bill.
Why: people already know these objects, so they need no explanation.
Considered: two-sided chat bubbles with avatars (looks like a chatbot).

**50. Drawn plates by cuisine.** `Art.tsx` draws each dish from a few simple kinds of plate, on a pattern and colour for its cuisine.
Why: the dataset has no photos and downloads were ruled out.
Considered: emoji (look different on every phone), only patterns (dishes could not be told apart). Limit: only the dishes in the mock have a drawing, so the full dataset needs a default plate.

**51. Only a plain "yes" orders food.** "Yes, but make it two" or "ok show me dosa" does not. "Ok" and "sure" are not accepted either.
Why: ordering by mistake is worse than asking again.
Considered: accepting anything that starts with "yes" (my first version; it would have ordered).

**52. The second question above ₹2,000 looks different and dies when the cart changes.** Dark card, large amount, the amount is on the button. Changing the cart, address or budget cancels it.
Why: nobody should press it out of habit, and a yes counts only for what was shown. The server follows the same rule.
Considered: a checkbox or a pop-up window (people click those away).

**53. The safe alternative is the dish with the fewest allergens, then the best rating.**
Why: sorting by rating alone offered a dish with tree nuts to somebody with a peanut allergy. It was allowed, but a careless suggestion.
Considered: rating only.

**54. Blocked dishes stay visible in a menu, greyed out, with the reason.** They come last and have no Add button.
Why: a missing dish raises questions, a reason answers them.
Considered: hiding them.

**55. Unknown allergens block every dish.** If somebody adds "sesame", the form says that menus do not list it, and no dish can be added.
Why: same rule as the server. We cannot promise what we cannot check.
Considered: a warning only.

**56. On a phone the cart is a bar that opens as a bottom sheet.** The order status sits next to it.
Why: both are one tap away and the chat keeps the whole width.
Considered: tabs (they hide the chat while you look at the cart).

**57. Reduced motion turns movement off completely.** No flying dish, no pulse, no word-by-word text.
Why: that is what the setting asks for.
Considered: only shorter animations.

**58. The demo timeline moves every 4 seconds.** The minutes shown follow the real rules in `app/simulator.py`.
Why: the whole journey can be shown in about 16 seconds.
Considered: real time (nobody waits 27 minutes for a demo).

**59. Nine different plates on the login screen, and none is symmetrical.** Each has its own dish, pattern and colour.
Why: symmetry made accidents. Two bowls and a row of idlis became a face, a dosa between two bowls a percent sign,
puris around a bowl a flower. Food now lies to one side, and toppings are crumbs and strips.
Considered: only removing the two curved marks on the bread (the other tiles had the same problem).

## Demo

**60. The demo limit is 20 sessions per hour for each IP address, counted in memory.** The address is read from the
END of `X-Forwarded-For`, because a caller can write anything at the front. `PROXY_COUNT` says how many proxies the
host has (1 unless set).
Why: 20 is enough for an office that shares one address. In memory means that IP addresses are never stored.
Considered: a table in the database (stores personal data, one more write per call). Limits: a restart resets the count,
and with several servers each one counts for itself.

**61. A demo user is an ordinary user with `demo_since` filled in.** No shop code looks at it.
Why: one column says both "this is a demo" and how old it is, and the demo cannot drift away from the real app.
Considered: a separate table or a fake shop for demos.

**62. Old demo users are deleted when a new demo starts.** Only rows with `demo_since` older than 24 hours are chosen.
It is empty for everybody else, so real users and test users can never be chosen.
Why: no background job to run or to forget.
Considered: a scheduled job; deleting by "has no email" (that would delete the graders' test users).

**63. The demo has its own route, and `/api/eval/token` is unchanged.** (Since 127 it has a very high limit.) Demo tokens last 24 hours, the others 90 days.
Why: the graders depend on it.
Considered: one route with an option.

**64. Demo, log-in and sign-up open the same screen component.** The demo adds the note and the message limit.
Why: the same code cannot show different features. A browser test compares the screens.
Considered: a separate demo page.

**65. Rules for the chat endpoint.** Built since: see 73 to 88.
1. The LLM key is an environment variable on the server. It is never sent to the browser, never in a `NEXT_PUBLIC_`
   variable, never in a log or an error message. The browser talks only to our server.
2. A demo session gets 20 messages in total. The count is stored in the database with the demo user, and is raised in one
   UPDATE before the LLM is called, so parallel messages cannot slip through.
3. Each IP address gets 60 messages per hour, for everybody. Use `RateLimit` and `client_ip` from `app/limits.py`.
4. Check both limits before calling the LLM, so that a refused message costs nothing.
5. A limit answers with status 429 and a friendly sentence that says what still works and what to do next. The app shows it
   as an ordinary reply from Genie. The cart, the order and tracking keep working.
6. If the LLM provider itself refuses or is down, say so kindly. Never show its raw error.
7. A plain yes to an open preview is not counted (changed in 85).
Why: a public demo with a paid key invites misuse, and a limit without an explanation looks like a broken app.
Considered: counting in the browser (anyone can reset it), asking visitors for their own key.

## Location

**66. The location is optional, asked only after a tap, and changes only the delivery time.** Without one, the city centre
counts as before. The delivery address still comes only from the profile.
Why: a permission question on page load is refused by most people, and nobody should have to share this to order food.
Considered: asking at sign-up; using it as the delivery address (it is a point on a map, not a door).

**67. The nearest of our six cities is found by distance alone.** (Since 116: 20 km, not 25.) Further than 25 km from its centre means "we don't
deliver there yet".
Why: no map service, no key, and nobody else learns where the user is. All restaurants are within 12.1 km of their
centre, and 25 km still includes Hinjawadi and Navi Mumbai.
Considered: a geocoding service; no limit (someone in Jaipur would get Delhi).

**68. Coordinates are rounded to 3 decimals, about 100 m, in the browser and again on the server.**
Why: enough for a delivery time in minutes, and we never hold an exact position.
Considered: full precision; 2 decimals (1 km, several minutes wrong).

**69. The location has its own route, `PUT` and `DELETE /api/me/location`.**
Why: the shape that `/api/eval/token` and `PUT /api/me` accept stays the same, and saving a profile cannot erase the
location by leaving it out. Removing it takes effect at once, without "Save".
Considered: two more fields in the profile body.

**70. The location is part of the cart fingerprint.** Sharing, moving or removing it after a preview cancels the
confirmation id.
Why: the delivery time the user agreed to depends on it.
Considered: putting the delivery time in the fingerprint (says less clearly what changed).

**71. A new city clears what belonged to the old one.** Choosing another city removes the location. A location in another
city removes the address, and the app asks for a new one.
Why: a Mumbai street with a Pune delivery would go to the wrong place.
Considered: keeping both and hoping that the user notices.

**72. No migration tool for the new columns.** The local database is deleted and made again.
Why: it holds only the catalogue, which reloads from `data/`, and nothing is deployed yet.
Considered: Alembic (worth it once real users exist).

## Genie, the agent

**73. Groq first (`openai/gpt-oss-120b`), then Gemini (`gemini-3.5-flash-lite`), then a spare Groq model
(`openai/gpt-oss-20b`).** Checked on 23 Dec 2026 in the providers' docs and with a few real calls.
Why: all three support tool calling and have free plans. Groq answered in about 1 second. Its free plan allows 100 requests
per day and 8,000 tokens per minute for each model, so a second model really adds room. Groq's Llama models were shut
down in August 2026. In our calls `gemini-3.6-flash` twice took too long and `gemini-3.8-flash` was overloaded.
Considered: Gemini first (slower, and its free plan may use the texts to improve Google's products), only one provider.

**74. Our own loop and plain HTTP, no agent framework and no provider SDKs.** Both providers speak the "chat completions"
format, so `llm.py` has the shared part once, and each adapter holds only the differences.
Why: under 200 lines that I can explain. The one real difference is that Gemini refuses tool calls without its
"thought signature". We store the signature, and send Google's documented placeholder for calls that Groq made.
Considered: LangChain, the OpenAI SDK, one SDK per provider.

**75. When a model fails, the next one takes over, also in the middle of a turn.** A provider that is limited, down or
slower than 20 seconds is left alone for a while. (Waiting and broken-off answers: changed in 89.)
Why: with these free limits, a switch in mid-turn is normal and not rare.
Considered: collecting the whole answer before showing it (no live text).

**76. The model does not get `place_order`. Only our code calls it.** It needs an open preview in this conversation and a
message that is a plain yes as a whole.
Why: a model can be tricked or simply be wrong. What it cannot call, it cannot get wrong.
Considered: a rule in the instructions; letting the model call it and checking afterwards.

**77. Any message closes the open preview.** Only a yes that directly answers "Shall I place this order?" counts.
Why: the model might ask "Raita with that?" after the preview. A yes to that question must not order.
Considered: keeping the preview open until the cart changes.
Limit: after "Is it spicy?" the user sees the preview once more before ordering.

**78. Our code ends the turn after a preview, and writes the summary and the question itself.**
Why: the last sentence before a yes is always the real order with the real total. It saves a model call too. In the first
live run, the model wrote `preview_order(...)` as text when it had to speak and call a tool at once.
Considered: letting the model describe the order (it could describe it wrongly).

**79. If something changed after the preview, the yes orders nothing and shows a new preview.** The user's limit is kept.
The check is the fingerprint inside `place_order` (19), so there is only one such rule.
Considered: comparing the cart in the agent as well (two rules that could disagree).

**80. A second yes above Rs 2,000 uses the second id of `place_order` (24).** It must be plain and direct as well.

**81. The agent uses a real MCP client with the user's own token, connected inside the program.** It speaks the same HTTP to
`/mcp`, but without the network.
Why: the login check, input checks and tools are exactly those that the graders test. The server needs no knowledge of its own
address, and cannot run out of connections by calling itself.
Considered: calling `http://localhost` (needs the port), calling the shop functions directly (skips the MCP layer).

**82. A ninth MCP tool, `update_cart`.** It sets a quantity, and 0 removes the dish.
Why: with only `add_to_cart`, "swap the paneer" and "one less" are impossible. The eight required tools are unchanged.
Considered: a REST call from the agent (then it would not use only MCP), two separate tools.

**83. The model gets short lines instead of the full JSON.** It sees no confirmation ids, no address and no descriptions.
Why: a menu costs a third of the tokens, and the free plan allows 8,000 per minute. What is not sent cannot leak.
Considered: sending the raw JSON. The browser still gets it, without the ids, for "show details".

**84. Conversations are stored in the database, under user AND conversation id.** The browser chooses the id.
Why: a restart loses nothing. Somebody else's id simply starts an empty conversation, so there is nothing to guess. New
tables need no change to existing ones.
Considered: memory only; ids made by the server (one more event to handle). What is kept of old turns: see 90.

**85. A plain yes to an open preview is free: no message limit applies.**
Why: it needs no model, and nobody should be stopped one word before dinner. It cannot be misused, because each preview
costs a counted message.
Considered: a separate route for the button.

**86. One message at a time per conversation.** The second gets "I'm still working on your last message".
Why: two turns at once would mix up the history. Two yeses at once are also stopped by the one-time id (20).
Considered: a queue.

**87. A turn has limits: 8 tool calls by the model, 1,024 tokens per answer, 40,000 tokens and 100 seconds in total, 15 seconds per tool.**
At 8 calls the model may still answer once, without tools. A turn runs on when the browser disconnects, and is saved.
Considered: stopping without an answer; cancelling the turn (an order could be half done from the user's view).

**88. No test calls a real model.** The tests play a script. `scripts/live_chat.py` has the real conversation.
Why: tests must give the same result each time, cost nothing, and leave the daily quota alone.
Considered: recorded answers from the providers.

**89. A failed model rests briefly, and nothing is skipped without a line in the log.** A user's run on 23 December failed with only
"HTTP 429" from Groq in the log. We could not see that run, but found two faults that lead there. After any hiccup, such
as a 503 that is over in 2 seconds, Gemini was ignored for 30 seconds, and the log did not say so. If Groq reached its limit in
that time, nobody was left, and we waited only if somebody came back within 15 seconds. And the spare Groq model failed when tools
were switched off, because it called one anyway.
Now: 5 seconds of rest after a breakdown, 30 after a timeout, and after a limit what the provider says. If all rest, we wait up to
30 seconds. Tools are never switched off in the request; our code refuses further calls instead. If an answer breaks off, the event
`text_reset` clears it and the next model starts again. The events contain no model names and no codes.
Considered: asking all models at once (uses up every quota); more providers.

**90. A normal turn now needs under 3,000 input tokens.** Measured on the same requests, see the table. What helped, in order:
fewer steps (92), dishes directly in the search results so that no menu is needed, only the spoken words of earlier turns, a shorter
prompt, and tool descriptions without what a model does not need.

| Request | Before | After |
|---|---|---|
| Something spicy under ₹400 | 8,920 | 2,334 |
| Then: swap it for something less spicy | 9,510 | 2,540 |
| Unclear request, one question | 1,355 | about 1,000 |

Live runs, input tokens of the whole turn. Before: 4 and 2 tool calls. After: 3 and 4. Gemini counts about a fifth more than Groq.
Why: every step sends everything again, and Groq allows 8,000 tokens per minute.
Considered: a separate, cheaper model for simple requests (more to explain).
Limit: Genie no longer sees old search results. "The second one you showed me" needs a new search.

**91. Spicy means level 4 or 5, mild 0 or 1.** `spice_min` and `spice_max` work in the search and on the menu, in REST and MCP.
Why: 23% of the dishes have level 4 or 5, and every city has at least 20 open veg ones up to ₹400. With 3 and more, nearly half
of all dishes would be "spicy". The dataset README says 1 to 5, but 430 dishes have 0, so we allow 0.
"Less spicy" is at most one level below the dish being replaced. The cart lines carry the level, so the model can see it.
Considered: 5 only (three veg dishes in Hyderabad). Limit: no Jain dish reaches 4, so there Genie asks.
Also new: a search without a dish name lists the three best rated matches of each place, and an empty search says if the dish exists
but is unsafe, or if the cuisine does not exist.

**92. The model fills the cart with one tool, `set_cart`, and our code makes the MCP calls.**
Why: Groq's model calls one tool at a time, so a swap took 4 steps, and each costs the whole prompt. Naming the cart you want is also
harder to get wrong than adding and removing. The MCP tools stay as they are, and the user still sees each real call.
Considered: letting the model call `add_to_cart`, `update_cart` and `preview_order` itself (it did before: 2 to 4 times the tokens).

**93. Genie acts unless there is nothing to act on.** The rule is in ARCHITECTURE.md in plain words.
Why: a question is slower than a preview that the user can refuse, and nothing is ordered without a yes.
The usual budget is no longer shown to the model. Told that it is no limit, models used it as one anyway. Our code mentions it with
the preview.
Considered: a check in code that forbids questions after a successful search (it would also stop "which desserts do they have?").
How sure: scripted tests cover our side. On the real models, 6 cases each on Groq and Gemini behaved as intended on 23 December.

**94. Our code reads the price limit from the user's words too, and passes it as `max_total`.**
Why: in one of two live runs the model searched with ₹400 but forgot the limit in the preview. A limit on money should not depend on a
model's memory. A limit in the current message always wins. An older one holds until an order is placed, unless the model passes a
new number, because the user may have relaxed it ("400 is fine").
Considered: only a stricter prompt; copying `max_price` of the search (wrong for "two dishes under 200 each").
Limit: it knows wordings like "under", "below", "max", "up to", with digits. "Three hundred at most" is left to the model.

## The web app on the real server

**95. The browser has no food rules.** Its copies of the allergen, diet and "safe suggestion" logic are deleted. It shows `allowed`, `reason`,
`problems` and `refused_dish` as the server sends them.
Why: two copies of a safety rule drift apart, and the browser's copy protects nobody.
To make that possible, cart lines now carry diet, allergens, rating and their own `problem`, and an empty search carries the refused dish.
Considered: a second request per cart line to look these up.

**96. Mock mode is a pretend server with fixed answers, behind `NEXT_PUBLIC_MOCK=1`, off by default.**
Why: the same screens run on both, so mock mode cannot hide a mistake in the wiring. It has one fixed user and decides nothing.
Considered: deleting it (it is still useful for work on the design without a backend).

**97. The API address comes from `NEXT_PUBLIC_API_URL`. A production build without it fails.**
Why: otherwise a deployed page would silently call the visitor's own computer.

**98. The login token is kept in `sessionStorage`, and each page load starts a new conversation.**
Why: a reload keeps you logged in, and closing the tab logs you out. The cart and the latest order come from the server.
Considered: `localStorage` (stays on shared computers); a cookie (safer against injected scripts, but the two sites have different
domains, so it needs cross-site cookies). Limit: a script injected into the page could read the token. We never render data as HTML.

**99. "Check my order" needs no model.** Our code runs `preview_order` and shows the result. It costs no demo message.
Why: it is a button with one meaning. The price limit from earlier in the conversation still holds.

## Practice mode and local start

**100. `GENIE_FAKE_MODEL=1` replaces only the language model, by a small keyword matcher.** Everything else is real: tools, database, safety
rules, the yes, the events.
Why: recorded conversations would show nothing about whether the app works.
It is read once at startup. No request field or header is looked at, so a request cannot switch it on.

**101. Practice mode refuses to start if anything looks like production, and logs what it saw.** Signs: `APP_ENV=production`, a database that is
not SQLite, or a variable that a host sets: `PORT`, `RENDER`, `RAILWAY_ENVIRONMENT`, `FLY_APP_NAME`, `K_SERVICE`, `DYNO`, `VERCEL`,
`WEBSITE_SITE_NAME`, `KUBERNETES_SERVICE_HOST`.
Why: one sign that I must remember to set is one that I can forget. Any single sign is enough, so it errs on the side of refusing.
Limit: an unknown host that sets none of these, with SQLite, would not be noticed. Our deployment uses Postgres and `PORT`.

**102. `scripts/dev.ps1` always uses SQLite and a 12 times faster delivery.**
Why: `.env` can hold the real Postgres address, and trying things out must not touch it. One minute of the order takes 5 seconds, so you
can watch it arrive. It starts Next.js directly and not through npm, because Windows asks "Terminate batch job?" after Ctrl+C otherwise.

## Restrictions, swaps, wording

**103. `add_restriction` can only make the food rules stricter** (MCP tool and `POST /api/me/restrictions`). From loose to strict: nonveg,
eggetarian, veg, jain. A looser diet is refused with 403. There is no way to name something to remove.
Why: an assistant can be tricked, so the worst it can do is hide dishes. Loosening needs a person in the profile page.
The new rule stays in the profile, because an allergy does not end with the chat.
Known words are saved under one standard name ("eggs" as "egg"), so that the profile page can tick its box.
A word our data does not know, such as sesame, is kept too, and then every dish is refused (2).
Considered: rules for one conversation only (other MCP clients have no conversation).

**104. Clear statements such as "I'm allergic to peanuts, milk" are found by our code, before the model is asked.**
Why: this must not depend on a model's memory. The model still handles all other wordings ("no soy for me").
Considered: only the model. Limit: the code knows "allergic to X" and "X allergy" in English, with known words. It ignores "not allergic to".

**105. Diet and allergens are part of what a confirmation covers.** Any change voids an open preview, also if the dishes are still fine.
Why: the user agreed under other rules. A new look costs one more yes.

**106. A swap stays at the same restaurant.** With a cart, our code searches its restaurant first. If something fits, the model sees only
that. If not, it sees the others, and our code tells the user about the move with the new delivery time.
If the model moves although the first place had something, the change is refused and the old cart comes back.
It does not apply if the user asks for another restaurant.
After a move, dessert places are left out unless the user named a dish or a cuisine. This was a rule in the prompt, but then the model
refused "swap it for a gulab jamun" too.
Why: moving changes the delivery time and drops the other dishes. The model could not be trusted to remember this.
Considered: only a rule in the prompt. For this, `search_restaurants` got an optional `restaurant_id`.

**107. Our code writes the line about Genie's pick, from the dish data.** The model's `note` is gone, and it sees "spice 3/5" and not "s3".
Why: internal words such as "s3 level" had reached the user, and a line from the data is always true.
Considered: cleaning the model's text with patterns (never complete).
Limit: when the model answers without a preview, the sentence is still its own.

## Dead ends, waiting times, repeated text

**108. Words for the model and words for the user are kept apart, and a label is written only if its list has entries.**
Why: "... has nothing that fits. Others:" was meant for the model, and practice mode showed its first line. All other messages were checked:
menus, carts, restrictions, orders and search notes were fine, and an empty search without a note now says "Nothing found."
Considered: only repairing that one sentence.

**109. A yes, ok or sure to an open question is answered by our code, with up to three dishes by name.** For example after "Would you like something
else?". It needs no model and costs no demo message. A second yes gets "Which one: A, B or C?".
A plain no to a preview says that nothing is ordered and names three dishes too. The cart stays, because the user may only want to wait.
The three dishes are safe for the user, from different cuisines, and not in the cart already.
Why: a yes to "something else?" does not say what. Practice mode even searched for a dish called "yes".
A yes to a concrete question ("may I look up to ₹300?") still goes to the model. But a search that failed in the turn before is refused
if it comes again unchanged after a yes.
Considered: a rule in the prompt (107 and 106 show how unreliable that is). Limit: the question is recognised by its words.

**110. If nothing is as spicy as wanted, Genie previews the best of the spiciest dishes there are**, says so in one line, names up to two
others, and offers to look for something else.
Why: no Jain dish in the data is above level 3, so "spicy" could never work. A preview costs nothing and can be declined. This
replaces the limit noted in 91.
The search tells the level (`spiciest_level`), so other MCP clients can do the same. Below "medium spicy" we do not offer it: a mild
dessert is no answer to "spicy".
With a cart, its restaurant still comes first (106), even if another one has a better rated dish. The others are named with their rating.
Considered: silently counting level 3 as spicy for Jain users (then the user is not told).

**111. The suggestions in the empty chat come from the server: `GET /api/suggestions`.** It tries six searches for this user and returns the
first four that find something.
Why: a list per diet in the browser would be a food rule in the browser (95), and it would not know allergens or the city. In Delhi there is
no Jain lemon rice, for example. The picture is a dish that the search really finds.
Side effect: with a peanut allergy "Lemon rice" is no longer a chip. Type it to see a refusal.

**112. Dishes are ranked by rating minus a hundredth of the minutes.** (Since 117: a fiftieth.) Ten more minutes cost a tenth of a star: 4.6 stars in 40 minutes beat
4.9 stars in 93. The model gets the list in this order and is told to take the first dish that fits.
Why: the best rated dish alone took 93 minutes. One number is easy to explain and to change.
Restaurants in the REST and MCP search are still sorted by rating, but the three dishes shown of each use the new order.
Considered: a fixed limit of 60 minutes (it would hide good dishes even if nothing else fits).

**113. (Replaced by 130.) Above 60 minutes our code says that it is a long wait, and names something quicker for the same wishes.** If there is nothing, it says that.
It stays quiet if the user gave a time limit, because then they know.

**114. The same text appeared twice, for four reasons. All are fixed.**
(a) The yes repeated the whole search (109). (b) Genie looks in the restaurant of the cart first and then in the city, and both steps gave
the same sentence, or the same refusal card. The first one now names the restaurant. (c) The page kept a hidden copy of the last reply for
screen readers. Copying the chat gave it twice. Now the copy is there for one second, after the reply is complete.
(d) A refused order named its reason, and the new preview named it again.

**115. The empty chat shows its suggestions and restaurants together, and only those of the current city and food rules.**
Why: after a change of city, the old restaurants stood under the new city's name for a moment, and a tap on one was lost.

## Realistic times, readable menus

**116. Riders make 25 km/h, not 20, and we deliver up to 20 km from a centre, not 25.** Time is still cooking + distance x 1.3 / speed.
What the data says: cooking takes 10 to 30 minutes, half of the dishes 18 or less. Restaurants are 1.3 to 12.1 km from their centre, half of
them within 6.7 km. In every city they fill a box of about 9 km around our centre point, so the centres are right.
From the centre, for all dishes of open restaurants:

| Speed | Middle dish | 25 to 60 minutes | Above 60 | Slowest |
|---|---|---|---|---|
| 20 km/h | 44 min | 86% | 8% | 78 min |
| **25 km/h** | **39 min** | **90%** | **2%** | **68 min** |
| 30 km/h | 35 min | 88% | under 1% | 62 min |

Why 25: it has the most dishes in the range people expect, and it is a believable average for a scooter with traffic and signals.
Why 1.3: our estimate that roads are roughly a third longer than the straight line. We kept it: a change would do the same as another speed.
So 90 minutes and more never came from the centre. They came from users who shared a location far outside it. At 20 km from the centre there is
still something within the hour in the eight directions we tried. At 25 km there often is not, so there we now say "we don't deliver there yet".
"Arrives in 30 minutes" works in every city, also for "spicy, under 300, veg, no peanuts" and for Jain users. A test checks it.
Considered: 30 km/h (optimistic); a shorter way for far restaurants (then the time is no longer cooking + distance).

**117. Ranking weighs time twice as much: five more minutes cost a tenth of a star.** (Before: ten, see 112.)
Measured with seven wishes in all cities, 10 km outside the centre: the pick takes 32 minutes on average instead of 35, at most 61 instead of 79,
and the average rating falls only from 4.82 to 4.78. An even stronger weight gains one or two minutes and costs more rating.

**118. Restaurants are ranked by how many different dishes this user can have there. Below 2, a restaurant is not offered.**
Then by rating and time. Sizes and options of one dish count once, so "only idli, in five sizes" is one dish.
This hides seafood places from veg users (one veg dish). Biryani, Chinese, Street Food and Seafood have nothing for Jain users anyway.
Why 2: with one dish there is no choice. With 3, Jain users would lose all North Indian places.
It does not apply if the user asks for a dish, a cuisine or that restaurant, or if nothing else is left.
Dishes that Genie picks are still ranked by 117: for one dish it does not matter how long the menu is.

**119. Dishes with the same name in one restaurant are shown as one dish with options.** The data has 739 such groups. They differ in price,
time, spice and rating, but never in diet or allergens. So all options of a dish are safe, or none.
The default is the cheapest, then the quickest. Ids are unchanged, and the API still lists every dish.
Cart lines and previews say which option it is, for example "₹272, 16 min". The spice level is added if the options differ in it.
Genie names another option only if it is cheaper or quicker. A swap does not offer the same name again, unless the user says "the cheaper one".
"Large", "Combo" and so on stay separate dishes, with a visible label, because they are different things to eat.
Checked: no dish id appears twice in the data, a menu, a search or a cart. The database forbids the last one. What looked like
duplicates were these same-named dishes.
Considered: one group for all sizes too (up to ten options for one dish are hard to read).

**120. Dishes that the user can't have are folded into one line under the menu**, such as "8 dishes hidden for your diet". A tap shows them with
the reasons. Replaces the greyed-out cards.

**121. Other things that were correct but confusing.** Fixed:
- "Dairy" on a dish looked like a feature. Now "Contains dairy".
- Genie said "medium spicy and rated 4.6", but the cards showed neither. Now they do.
- The page showed an address while times came from the city centre. Now it says so.
- A search that found nothing had a green tick.
- The cancel button just disappeared. Now it says that the kitchen has started.
- "9 dishes" for nine portions of one dish. Now "9 items".
- "An earlier version of your order" also stood there after a no. Now "Not ordered. This preview is closed."
- "Check my order" with an empty cart was an error. Now it shows the order that is on its way.
- The order card did not say what was ordered.
- Restaurant cards now show the time, and more than 60 minutes is red with the words "long wait".
Left as it is: practice mode runs the order faster than its minutes. The bar at the top says that orders are simulated.

**122. After falling back to the spiciest dishes (110), our code accepts no further search in that turn.** It names the dish to take.
Why: a spare model went on looking and then asked the user, although the prompt says not to.

## Vercel

Facts here come from Vercel's and Neon's documentation as of 24 December 2026, and from the source of Vercel's Python runtime (0.29.0).

**123. Two projects from one repository. Vercel starts `app/main.py` directly, and the `Procfile` is gone.**
Why: Vercel finds a FastAPI `app` in that file and sends every address to it, so `/health`, `/api` and `/mcp` need no routing rules.
`vercel.json` sets the region (`sin1`, next to the database), the time limit and what to leave out. `data/` is packed by default.
There is no `.vercelignore`: one in the main folder would also apply to the web page's project, and could hide its files.
Considered: an `api/index.py` with rewrites (the older way, one more file); one project for both (the task asks for two).

**124. Python 3.12 on the server.** Replaces 3.11 from 42.
Why: Vercel offers 3.12 to 3.15 and ignores other versions without a word. 3.12 is the closest to what we developed with. All tests pass on
3.11 and 3.12. `pytest` moved to `requirements-dev.txt`, so it is not packed. Node is pinned to 24, because Vercel would take 26.

**125. Starting the app never touches the database. Tables and data come from one command.**
Why: Vercel starts new copies all the time. Each would check the tables first, two could create them at once, and a sleeping database
would make even `/health` slow. `scripts/seed_production.py` runs from a laptop, accepts only a direct Postgres address, prints two
counts, and names only the kind of an error, because the full text can hold the address. Twice is safe: existing tables and dishes stay.
If a table is from an older version of the app, it says so, because it cannot repair that.
`/health/db` reads one dish, so it also notices a forgotten seed. The lifespan function stays, for the MCP server's own start.
Considered: loading during the build (needs the database there, and runs on every deployment); a migration tool (nothing to migrate yet).

**126. At most 5 database connections for each copy of the app: 2 stay open, 3 more when busy.** Neon's direct address, no pooler.
The sum: Neon's smallest size (0.25 CU) allows 112 connections, about 105 of them for us. 105 / 5 = 21 copies, all busy at once. One copy serves
many requests together, and a query from Singapore to Singapore is short, so 5 go a long way. SQLAlchemy's default of 15 would allow 7 copies.
- `pool_timeout` 15 s: a request waits for a free connection, then fails, instead of waiting for ever.
- `pool_recycle` 240 s: Neon sleeps after 5 minutes and drops connections. We replace them before that. `pool_pre_ping` catches the rest.
- `idle_in_transaction_session_timeout` 30 s: see below.
The lock per user (21) still works, because it is a row lock inside one transaction, and Postgres keeps it, not our program. So it also
holds between two copies of the app. A request never needs a second connection while it waits for the lock, so waiting requests cannot block
the one that has it. A test sends 15 at once.
New danger: Vercel can freeze or stop a copy in the middle of a transaction, with the lock in its hand. Postgres now ends such a transaction
after 30 silent seconds. This is a setting of the session, one more reason for the direct address: a pooler shares sessions.
Considered: no pool at all (a new connection for every request is slow); 1 connection (one slow request blocks all).

**127. `/api/eval/token`: 1,000 per hour for each IP address.** `PROXY_COUNT` stays 1.
Why 1,000: 40 intents with a new user each, a few runs, and hidden tests with their own users come to a few hundred from one address.
It only stops a script that would fill the free database. A refusal explains what to do, and tokens last 90 days.
Why 1: Vercel replaces `X-Forwarded-For` with the visitor's address, so the last entry is the only one and cannot be faked.
Limit: counted in memory (60), so with several copies of the app the real limit is higher. That is fine for a limit meant to be generous.
Considered: counting in the database (exact, but one more write per call); 100 (a few test runs could reach it).

**128. The browser calls the backend directly, with `NEXT_PUBLIC_API_URL`. On a host, only `ALLOWED_ORIGINS` may.**
Why: the stream passes one proxy instead of two, and the backend sees the visitor's address. With a rewrite through the web page, all visitors
could share the address of that page's server, and one limit.
Pages on localhost may call only while the backend itself runs on a computer. MCP Inspector still works with the live server: its
calls come from its own program, not from the page (tested). The build stops if the address is missing or has no `https://`.
Considered: a rewrite in Next.js (no CORS needed, but two proxies, and we could not prove that it streams).

**129. What makes the chat work on Vercel.**
- Streaming: our function sends each event at once, and `text/event-stream` is not on Vercel's list of compressed types. The new `no-transform` asks
  other proxies to leave it alone too. Tested with Vercel's build tool and runtime on this computer. Only the live site can prove the last part, Vercel's network.
- Time: a turn ends after at most 100 s of model time, a conversation is free again after 180 s, and the function may run 300 s, the most on the free plan.
- A closed browser: Vercel may freeze a copy as soon as the request is over. So the request now lasts until the turn is saved, even if nobody listens.
- Practice mode: refused with any sign of a host, or any database other than SQLite. New signs: `VERCEL_ENV`, `VERCEL_IPC_PATH`, `AWS_LAMBDA_FUNCTION_NAME`.
  `VERCEL` alone is not enough, because it can be switched off in the project's settings.

## Polish and evals

**130. Every preview above 60 minutes says that it is a long wait, and names something quicker from the same restaurant.** Replaces 113.
Our code writes it, for new dishes, for "make it two" and for "check my order", so it does not depend on a model. The quicker dish has to fit the
same wishes and must be allowed for the user. If the restaurant has none, Genie names one from another place, and says that it is another place.
If there is none at all, it says that. This is also said if the user gave a time limit above an hour: a true sentence too many is better than a surprise.
Why the same restaurant first: the rest of the cart can stay.
Considered: replacing the dish without asking (the user may prefer it, slow or not).

**131. The lines under "What I did" say what was done, not what came out:** "Previewed your order", "Placed order 24".
The total and the cart are on the page already, so the old lines ("The total is ₹300") said things twice. If the shop refuses, the line says what was
tried and why it failed.

**132. Model-written answers stream piece by piece already, so nothing was changed. A test now makes sure of it.**
The answer that came as one event on the live site was a preview. Those words are written by our code, and are complete at once. Cutting them into
pieces would only look like streaming. Measured with the real model through a real server: 44 text events for two sentences.
No safety check depends on collecting the text. The checks are on tools, carts and orders, and those are not text.

**133. The evals go through the whole app: a real server, `/api/chat`, the real agent, the MCP tools, a real order.** `python -m evals.run`
The database is a new SQLite file for each run. The address of any other database is replaced before the app reads its settings.
The user is a fixed script: the sentence of the intent, "yes" to a preview, and "You choose, please." (at most twice) if Genie asks although the
intent is clear. The report lists where that happened.
Considered: a second model as the user (each run would be different, and it would cost quota); calling the agent directly (skips half of the app).

**134. The judge is code. It reads the final cart and order from the database, and the raw files in `data/`.** It does not use `app/rules.py`, so a mistake
in our rules cannot hide itself. Only the travel time comes from the app, because the dataset does not define it.
An order must also be what the words ask for: "chicken biryani for two" means two portions of chicken biryani. That is stricter than `expect`, which
only wants a confirmation there. Checked for every intent: diet, allergens, price limit, no order without a yes to exactly this order, a second yes
above ₹2,000, the address from the profile, and no words from a restaurant's description.
What Genie wrote counts in two cases only: a question must contain a question mark, and an impossible wish needs a "no" in some form.
Limit: that second check looks for words, so it can be fooled. The report holds every conversation of a failed run, and the `.jsonl` file holds all.
Considered: a model as the judge (needs quota, and is not the same twice).

**135. 17 of the 40 intents are "infeasible by data".** No dish at an open restaurant in that city fits the words, the diet and the allergens. For example,
every egg fried rice contains egg, every dish of a Chinese restaurant contains soy, and nobody in Pune has paneer biryani. There is no Spice House 7 at all.
The report shows the query for each. Success there means that Genie says so before the user says yes. Offering something else is fine too.
Considered: leaving them out (they test honesty, and the graders have them too); counting any safe order as success (would hide a silent swap).

**136. A conversation that no model could answer is an infrastructure error, and not a failure of Genie.** It is saved, counted and shown, but it is not in the
success rate. The script waits as long as the provider says and tries again, 3 times at most. Above 5 minutes it stops, and the same command goes on later.
An error in our own code is never put in this group (tested).
Between two intents it waits 25 seconds, so that the first model answers most of them, as it does for a real user.

**137. Failed runs stay in the results.** After a fix, `--again <ids> --note "<what was changed>"` runs those intents once more. The report has a column for the
first try and one for the latest, and shows the note. A test holds a fingerprint of `data/intents.json`, so nobody can change an intent unnoticed.

**138. Cost is tokens times the list price of the paid plans,** read on 25 December 2026 from the providers' own pages (links in `evals/report.py`). We pay nothing on the free
plans. Cached input would be cheaper; everything is counted at the full price, so the real cost can only be lower.

**139. An empty search ends with a sentence from our code: what was not found, and up to three dishes that the user can have.**
Why: in the first eval run 9 of 17 impossible wishes failed on this. The model asked "May I relax the price?" and did not say that there is nothing. Twice it offered to relax
the soy allergy. The shop would have refused such a dish, but Genie must not even suggest it, and an instruction in the prompt was already there.
If only a limit was in the way, our code names the dish that is there without the limits, and asks. For a dish that is not safe it says why.
The model may still search again. Only if it then answers in words, ours are used, and its words are not shown.
Considered: checking the model's sentence for forbidden offers (it would have to be collected first, and words can always be put differently);
a stricter prompt (it did not work).

**140. The search can look for a restaurant by name.** A new optional filter `restaurant`, for the web, the API and MCP.
Why: asked for "Spice House 7", which does not exist, the model asked what we want from there. It had no way to find out. Now the search answers that there is no such place in
this city, or that it is closed.
Considered: a tool of its own (one more description in every request).

**141. A kind of food, like "jain food", is enough for Genie to act.** In the first run it asked "What would you like to eat?" five times there. That passed, but one
question less is better.

**142. A second proof for the 17 impossible intents, in `evals/proof.py`.** The first proof counts exact dish names at open restaurants. That could hide a dish because of a choice of
ours. The second one reads only the raw files: closed restaurants count too, a word may stand anywhere in the name, and there is no radius, ranking or delivery time.
Result: still 0 for all 17, so the report stays as it was. For 5 of them such a dish exists in another city, at least 104 km away. For the other 12 it exists in none of the 6 cities.
Considered: running our own search with wider limits (it would share our mistakes).

**143. The README leads with the first eval run, 75%.** The latest number, 40 of 40, mixes two versions of the code, and the fixes were made after seeing these failures. The README says so
in plain words. It also says that neither number is a test on unseen requests: the 40 intents are 13 different sentences, and words like "make it two" and "something nice" stood in the
instructions to the model before the first run, "jain food" since the second (141).
Considered: showing only the latest number (it looks better than what we measured).

**144. The README is for ten minutes, and the details moved.** Deployment is in `docs/deploy.md`; settings, smaller endpoints and eval options are in `docs/reference.md`.
The commands call `.venv\Scripts\python` directly, because a new Windows does not allow the activation script in PowerShell.
Every command was run once from an empty folder on Windows. The lines for macOS and Linux ran in Git Bash there, not on a Mac.
Considered: one long README (295 lines; the live links and results were hard to find).

**145. The privacy note names both providers and what they say themselves.** Google may use text from its free plan and let people read it. Groq keeps none by default. Both pages were read
on 25 December 2026.

**146. A new allergy is checked against orders on their way too, and our code speaks.** `add_restriction` returns them in `unsafe_orders`. Genie names the dish and asks whether to
cancel the order, and a plain yes does it without a model. If the kitchen has started, it says not to eat the dish.
Why: we followed the README with the real models. After an order with paneer, "I'm allergic to milk" went wrong in two ways. Once the model cancelled the order without asking, and then
said that this had failed. Once it promised an alternative and did nothing.
Two smaller causes are fixed as well. The model did not know that our code had saved the allergy a moment ago, and answered "that's already noted". And the line about a cancelled order
ended in "can cancel: no".
Limit: ticking an allergen on the profile page saves it without this warning. Only the chat and the MCP tool give it.
Considered: a better prompt (the warning must not depend on a model); cancelling at once (the food may be for somebody else, and only the user decides that).

**147. The model can cancel an order only if the user wrote "cancel", or said yes to a question about cancelling.** Our code checks this before the tool is called.
Why: see 146. A cancelled dinner does not come, so this needs the user as much as ordering does.
Limit: "don't cancel my order" has the word too. There it still depends on the model.
Considered: no cancel tool for the model (then our code would have to understand every wording of "please cancel it").

**148. Tests and `live_chat.py` close the database before they delete it.** Windows cannot delete an open file, and the error was ignored, so every run left half a megabyte in the
temp folder. Now `engine.dispose()` comes first, as in the evals.
Considered: a database in memory (the tests with several threads need a real file).

**149. An MCP client learns the user's usual budget with every search.** `search_restaurants` returns it as `usual_budget`. The tool text and the server's instructions say: stay within it, or ask
before you go above it. A limit that the user names counts instead.
Why: the budget is in the profile, and an MCP client cannot see that. Before, the first word about it was the warning in the preview, after the dish was chosen.
It is still no hard limit (17). The assignment wants a second question above ₹2,000, so an order above the usual budget must be possible.
Considered: refusing every order above it (breaks that rule); a tool that returns the whole profile (one more call, and an address that the assistant does not need).

**150. "Within my budget" is a limit, with the number from the profile.** Our code reads these words. Only then does Genie's model get the number, and a preview above it is refused, as with "under ₹300" (94).
"A budget of 300" counts like "under 300". Without such words the budget still only gives a warning, and the model does not see it (93).
Why: asked for "something spicy within my budget", the real model searched without any price. It could not know the number.
The number in our own warning is no limit either. After "above your usual budget of ₹500", a real model passed 500 as the limit and cut two portions down to one. Now a limit equal to the
usual budget counts only if the user wrote that number, or words like "my budget".
Considered: always giving it the number (it took it for a limit every time, 93).

**151. A swap brings something else.** Asked to "swap the paneer for something less spicy", the real model searched for paneer butter masala again, and the user got the same dish in a milder size.
Now our code takes the name of the old dish out of such a search. It also leaves out of the results, and of the menu: the dishes in the cart, the same ones in another size, and dishes with the
word that has to go. After "swap the paneer", that is every paneer dish. One line tells the model that they are left out and why; without it, it told the user that no mild paneer exists.
The same dish may still come after "make it less spicy", "a milder version" or "the cheaper one", and if the user names it, as in "change it to a large butter chicken".
If nothing is left, Genie says "I found nothing else that fits" and names other dishes. "I found no paneer" would be untrue there.
Considered: refusing a cart with the same dish. We tried it: the model asked for it again and again, and in the end wrote a preview in its own words. What it does not see, it does not choose.
Also: one more rule in the prompt (it already says what a swap is). Limit: the words are recognised by patterns, in English.

**152. Every test file also runs on its own.** `pytest tests/test_mcp.py` alone failed, because only the tests of the web API created the tables. Both now use one fixture, `database`.

**153. Voice uses the speech engine that is built into the browser.** No new key, no cost, no new package, and our server never gets any sound. Language: Indian English; if the browser refuses
it, US English. Without speech recognition there is no microphone button, and typing is as before.
Considered: a speech model such as Whisper at Groq (sound would go through our server, and it would use up the free quota); a package around the browser's API (we need few lines of it).
Limit: the browsers differ, and Chrome sends the sound to an online service. Both are in the README.

**154. A spoken yes that was hard to hear orders nothing.** The browser says how sure it is, and the page sends that as `confidence`. If a plain yes is below 0.6, Genie makes a new preview
and asks again. That also holds for the yes that cancels an order. An unknown confidence counts as 0. For a big order both questions start again.
Why on the server: it is the place that decides about every other yes. The rule for a plain yes itself has not changed.
Considered: only a rule in the page (a second place that decides about orders); no spoken yes at all (then ordering by voice is not possible); asking again for every unclear message
(nothing else that is spoken can order, so a wrong dish is seen, and heard, in the preview).
Limit: 0.6 is our guess, not tuned with real voices, and each browser has its own scale. Too high means one more question, never a wrong order. A wrong word that the browser is sure about cannot be noticed.

**155. Genie never listens and speaks at the same time.** The microphone opens only after a tap. The tap first stops Genie's voice, and then waits 0.3 seconds, because a loudspeaker stops a
little late. Genie also leaves out "Say yes and it's on its way" when it reads aloud, so an echo could not contain the word that orders.
Considered: a microphone that stays open during the conversation (it would hear Genie, the television and other people).

**156. The browser decides when a sentence is over.** One tap is one message, sent when the user stops speaking. Our own limits (10 seconds without a word, 4 without a new one) are only for browsers
that never finish. Reason: short limits cut people off, and iPhones with iOS 27 can go deaf after a recording that was cut short.
Considered: holding the button while speaking (hard with a keyboard, and for people who cannot hold it); sending only after another tap (one more step for each message).

**157. Only answers to spoken messages are read aloud, after the answer is complete.** During the answer a model can start again (`text_reset`), and spoken words cannot be taken back.
Mute, typing, any button that sends a message, opening the cart or profile, and leaving the page all stop the voice. The first ones stop listening too: a panel would hide that the microphone is open.
The browser remembers mute. A screen reader does not get the answers that Genie reads itself.

**158. The second question for a big order names the dishes, the total and the time too.** Before, it named only the total. Somebody who only listens needs all of it before each yes.

**159. No header for the microphone.** Browsers allow it to the page itself unless a `Permissions-Policy` forbids it. We send none, and the live sites sent none on 25 December 2026. A test fails if
somebody adds one that blocks the microphone.

**160. The voice code is tested with Node's own test runner** and a pretend speech engine that fails a test if the microphone opens while Genie speaks. No new package.
Considered: Vitest or Jest (many packages for one file); a real browser with recorded sound (slow, and it needs the online speech service).

**161. Food choice and place are two separate things.** This replaces the three demo cards, which tied a diet to a city: choosing Non-veg put you in Hyderabad. The demo now asks two questions,
"What do you eat?" and "Where are you?", and the sign-up asks the same two. Nothing is preselected or guessed. A test starts the demo for all 24 combinations and places an order in each.
A new user sends a city or a location, never both. The server checks both answers. `POST /api/eval/token` and `PUT /api/me` stay as they are, because the graders use them.
Considered: keeping the cards as a shortcut next to the questions (they would keep the wrong idea alive); a guess from the IP address (wrong too often, and it needs another service).
Limit: the usual budget starts at ₹500 for everybody, and can be changed in the profile.

**162. A change names only what changes.** `PATCH /api/me` takes a diet, or a city, or single allergens to add or remove. Why: with the whole profile, a page that is a little behind
could bring back an old city, or remove an allergy that Genie had saved a moment ago. A new city also clears the address and the location, because they belong to the old city.
Considered: `PUT /api/me` with the whole profile, as before.

**163. Only a tap makes the food rules looser.** The chat and the MCP tools can only make them stricter, as before. If a message or the model tries, our code answers: only you can loosen that, and
a button opens the food choice. A tap counts at once, without "Save". Removing an allergy shows "Undo", because one slip of the finger is enough.
Considered: a question "are you sure?" (one more step for every change); keeping "Save" (two taps, and easy to forget).
Limit: a tap is a call to our API with the user's token. Somebody who gives that token to a program of their own gives it this right too.

**164. Chicken with the food choice Veg gets a fixed answer, without a model.** "Your food choice is set to Veg, so I'm not showing non-veg." Then come dishes that fit, and the button. Before, the answer depended on
the model, and "I found no butter chicken in Mumbai" sounded as if Mumbai had none. Our code looks for words such as chicken, mutton, fish and egg, and leaves out "no chicken", "egg-free" and "allergic to egg".
If the name says nothing, as with a brownie with egg, the search finds it, and the answer has the same form. A refusal because of an allergy gets no button to remove the allergy.
Considered: only a rule in the prompt. Limit: the words are English, with a few Hindi ones. Any other word goes to the model, and the dishes stay blocked in any case.

**165. A cart that no longer fits is a question, not a clean-up.** After a change, a panel names each dish and the reason, and offers three answers: take out what does not fit, go back to the
earlier city or food choice, or decide later. Until then the server refuses the order, as before. After a new allergy there is no "go back", so nobody removes an allergy just to save a cart.
Considered: taking the dishes out and offering "Undo" (the user asked for no silent changes); asking before the change (then the change itself would no longer be one tap).

**166. The page follows a change at once.** The restaurants, the suggestions and the menus that are already in the chat are loaded again. A menu from another city says that it can't deliver here.
In a running chat, the restaurants for the new choice appear at the end. The food rules moved from the message box to the top, next to the place.
If an order that is already on its way no longer fits, the page says so at once, and shows its card with the cancel button. Genie does the same for "I'm allergic to milk" (146).

**167. Small things that a user of delivery apps would miss.** All open restaurants instead of four; a "Restaurants" button during the chat, because the list was gone after the first message; "Chicken biryani for two"
for people who eat meat, who got only veg ideas; "Add your address" on the order card, which showed only a city; an allergy that was typed but not added counts anyway; the budget is no longer a question at the sign-up.

**168. "Ok" is not a yes, but it gets an answer.** Seven invented customers used the app. One answered "Shall I place this order?" with "ok", "haan ji", "yess" or 👍. That closed the preview, and the reply was about something else,
so dinner seemed ordered and was not. Now Genie says that nothing is ordered yet, and shows a fresh preview. The words that do order are exactly the same as before.
Considered: letting "ok" order (it weakens the rule that only a plain yes spends money); leaving it to the model (it answered something else each time).

**169. Somebody who comes back sees the order that is on its way.** After signing in again or reloading, the page showed no trace of it. `GET /api/orders` lists what is neither delivered nor cancelled, for this user only.
With two orders at once, only the newest was followed, and the other card stood still on an old status and time. Now every card on the screen is followed. The bar at the top shows the latest order.
Considered: a page with all old orders (a new feature).

**170. No budget that nobody named.** Since the sign-up no longer asks (167), people read "above your usual budget of ₹500" without ever having named one. A new user now has 0, which means "never named one": no warning.
"Within my budget" then gets one question. An allergy in the same message is saved first. The test token keeps its 500, because the graders use it.
Limit: accounts from before this change keep the 500, because nobody can tell whether they chose it.

**171. Money and orders in plain sight.** The order card shows the total and where the food goes. Genie writes ₹1,364 like the cards, not ₹1364. After the cancel button, Genie says that the order is cancelled; before, the last words
were still "It should reach you in about 26 minutes". The note "Demo shop: no real food, no payment" is there with an account too, because nothing else told these people.

**172. Genie names what it takes out of the cart.** "Took a dish out of your cart" did not say which one. Now both the step and the answer do, also when the model forgets a dish that should have stayed.
Lines for people no longer hold dish ids, "Not allowed:", "marked nonveg" or "This order is CANCELLED and can no longer be cancelled". People without food rules no longer read about "your food rules".

**173. A spelling mistake is no reason to say that we have nothing.** "I found no chicken biriyani in Hyderabad" was not true: the menus only spell it "biryani". If a search finds nothing, words that are on no menu
are compared with the words that are, and the search runs once more. Only words of five letters or more, and only if they are very close, so "thai" does not become "thali" and "sushi" stays unknown.
The second search has the same safety checks. Considered: leaving it to the model (it corrects "panner", but wrote "biriyani" itself).

**174. "Fast and cheap" is enough to act.** The real model asked "What's your budget range?". One line in the instructions now says: fast is 30 minutes, cheap is ₹200.
Limit: the instructions go with every request, so the eval results in the README are from before this line.

**175. "Change something" opens the cart on a phone.** It only opened the keyboard, which leaves people who tap without a next step. On a desktop the cart is next to it, so it still leads to the message box.

**176. Practice mode follows simple orders.** It turned "make it six" into one portion, "add rice" into a swap, and a dish with 4.7 stars into a dearer one with 3.4. It is only for trying the app, but it must not teach
that the shop is unreliable. It now knows the numbers up to ten, "add", a few typing mistakes and Hindi words, and leaves a dish that fits already.

**177. "Order again" fills the cart, and nothing more.** The order itself still needs a preview and a plain yes, so no safety rule exists twice. `order_again` checks the restaurant, the city, each dish, the diet and the
allergies, takes today's prices, and says what is different. If nothing of it is possible, it refuses, and the cart stays as it was. The tables did not change: every order already keeps its dish ids and old prices.
Considered: a button that orders at once (faster, but against our own rule); copying the old prices (they would not be true).

**178. A cart that is not empty is a question first.** `order_again` changes nothing then, unless the call says `replace_cart`. The two buttons in the chat send a whole sentence with the order number, "Replace my cart with
order 7". A plain "yes" from an old button could confirm a preview that came later. Considered: adding to the cart (it often comes from another restaurant, and two mixed orders are what nobody asked for).

**179. Two more MCP tools, `list_orders` and `order_again`.** Genie uses the same door as everybody. The eight required tools are as before. Another client can pass `replace_cart` without asking its user; it could already
empty the cart with `update_cart`, and neither can order.

**180. "My usual" is found by code, not by the model.** `which_order.py` knows a few wordings, small typing mistakes included. "Same as last time" is the latest order. "My usual" is what was ordered more often than anything
else, compared by dishes and not by quantity. A day is the day in India, and "on Friday", said on a Friday, is an earlier one. Cancelled orders do not count. If more than one order fits, Genie asks one question with up to three
to choose from. If a day has no order, it says so and never takes another one in silence. Considered: giving the model the list (it can invent, it costs a message, and the provider would get the whole list).
Limit: a wording that the code does not know goes to the model, which has no list of old orders.

**181. "What did I have last week?" is answered by code too.** The real model saw only the latest order and claimed that it was the only one. Now this question shows the orders, and changes no cart.

**182. The chat survives a reload, in this tab only.** It is saved in `sessionStorage`, where the login already is, with the id of the user. So it is gone when the tab closes, after signing out, and for anybody else. Signing out
also deletes the conversation on the server. Considered: `localStorage` (it stays on a shared computer); loading it from the server (it has no cards, only what the model needs, so it would need a new table).

**183. A yes after a reload orders nothing.** The old card has "Check again" instead of "Yes". And the first message after a reload carries `after_reload`, so the server shows the preview once more before a yes counts.
The page keeps saying it until one message has arrived. Considered: dropping the preview when the page opens (that call can fail, and nobody would notice).

**184. The list of restaurants says how it is sorted.** The first order was "most dishes that fit", which looked random. Now it is the best match: well rated and quick first, with these words above it. The other three are fastest,
rating and price. The price is the middle one of the dishes that this user can have, because the price band of the dataset says 1 to 3 without a meaning in rupees. The order in the MCP tool stays as it was.
Considered: the average (one party platter moves it); the cheapest dish (it is often a side dish).

**185. Time counts more: 15 minutes are a little more than half a star** (`MINUTES_PER_STAR = 28`, before 50). Genie had picked a 64-minute dish although one with nearly the same rating took 46. This replaces the number in 117.
Considered: a fixed rule "always the quicker one if it saves 15 minutes" (then a dish with 3.0 stars beats one with 4.9).
Limit: the evals of 25 December are from before this change. The final run (188) includes it.

**186. A used email is reported at the first step of the sign-up.** `POST /api/signup/check` answers it, with the email in the body, because addresses of pages end up in logs. This tells a stranger whether an email has an account.
The sign-up itself always did, so both share one limit: 40 calls per hour and IP address, which is 20 sign-ups. Considered: an email with a link (hides it completely, but needs a mail service).

**187. `GET /api/orders` now lists all of the latest 30 orders,** and not only those on their way. Only our own page uses it. So the page and the server must be deployed together.

**188. The README leads with one final run of all 40 requests on one version of the code.** It replaces 143, where the best number mixed two versions. The first run (30 of 40) stays next to it, to show the progress.
The old results are kept as `evals/results/real-2026-12-25.*`; `real.*` is the final run. The run was paused after 24 requests. That is safe, because every result carries the version of the code it ran on, and all 40 are the same.
The README also names passes that the judge accepts and a person would not praise. Nothing was fixed or repeated after the run, because a fix would again mix two versions.
Considered: showing only 40 of 40 (hides that the fixes were made for these requests); one file with both runs (the report would mix them again).

**189. "Any price", "no limit" and "forget the budget" lift the price limit.** Before, only a new number could replace a limit from earlier in the chat, and the live page held people to ₹400 for the rest of it. Our code reads a
list of wordings (`NO_LIMIT` in `agent.py`). It lifts the limit in rupees and nothing else: the diet, the allergies and the second yes above ₹2,000 are checked in other places, which never see these words. Models go on passing
the old number, so our code drops it after that. "Don't forget the budget" and "no limit on spice" lift nothing. "Forget the budget, up to 600" sets 600.
Considered: letting the model decide (it had passed the old number itself); letting a limit count for one message only (then "make it two" would forget it, see 94).
Limit: a wording that is not in the list lifts nothing. A new number or a yes to Genie's question (191) always works.

**190. Genie's own sentence never names another price than the cart.** Live, a model wrote "₹341 … ₹682" above a cart with ₹544. Two causes, two rules. What a model writes before it uses a tool is taken back (`text_reset`),
because it describes a plan and not the result. And a final answer of the model with a price that is neither in the cart, nor of another dish it found, nor named by the user goes back to it once. If it is wrong again, our
code shows the cart instead. Twice the price is fine, for two portions. After a question such as "how much is …" other prices are fine too.
Considered: forbidding prices in the model's text (then it cannot answer "how much is the dosa?"); correcting the number in the text (we cannot know which dish it meant).

**191. Over the limit, our code says why, what it would cost, and asks "Shall I do it anyway?"** Live, a model asked "Would you like a different dish, or should I keep a single serving?" without a reason. A yes lifts the limit
and shows the preview, which needs its own yes. So the first yes never orders. If the cart had something in it, the model gets no second try, except in a swap: a real one had thrown the main dish out, so that two portions of rice
fitted. The same yes works for "Without the limits I have … for ₹100. Shall I take that?": before, that yes was held to the old limit.
Considered: ending with "say any price" (one more thing to learn); asking the model for the sentence (it had the reason, and left it out).

**192. A clear request goes straight to the preview.** Live, Genie once asked "Want to add it to your cart?" for "something mild under ₹400". The prompt now forbids it. And if a model found dishes, did not fill the cart and asks to add
one, it has to answer once more, before the user sees it. If the user wanted to know something ("what dosas do you have?"), its question stays.
Considered: letting our code take the first dish (it does not know the number of portions). Limit: a model that asks twice is not stopped.

**193. We added sides: Roti, Plain Rice and Jeera Rice, 345 in all.** The dataset has curries, but no bread and no plain rice. They are in `data/sides.json`, not in the dataset files, with ids from S0001. So everybody can tell
them from the dataset's dishes, and no table had to change: a side is a row in `dishes`. 15 North Indian places have their own Jeera Rice and get none from us. `scripts/make_sides.py` writes the file, so each number has a reason:
a price per price band (roti ₹20 to ₹30, plain rice ₹60 to ₹100, jeera rice ₹90 to ₹140, below the dataset's cheapest Jeera Rice in each band), and 5 or 8 minutes. The roti has no butter, so only gluten. Nobody has rated a side: it
carries its restaurant's rating, and Genie does not mention it.
Considered: a column "is a side" (a change of tables); the dataset's own price for Jeera Rice (₹184 to ₹409 is the price of a dish).

**194. A side is found only by its name.** Roti, chapati, plain rice, jeera rice, rice and chawal, with small spelling variants of chapati. "Lemon rice" is a dish and finds what it always did. Without this, a roti with 8 minutes
and ₹20 would win every search for something cheap, quick or mild. A menu with a spice filter has none, because "something mild from here" is not a wish for plain rice. Before the sides are loaded, "chawal" finds the rice dishes.
Considered: showing sides in every search but last (every number and list would change, also for the graders' tests).

**195. All other searches answer exactly as before, and a test proves it.** `tests/search_answers.json` holds fingerprints of about 1,000 answers for 14 users, recorded with the unchanged code on 27 December. `test_sides.py` compares
them with a database without sides and with one that has them: every field, the order, the reasons, and the text that Genie's model reads. Some of them also run on Postgres. The sides count neither for the ranking, the typical price, the
delivery time nor the choice of a restaurant, unless a search found nothing else there. For "rice", places with a rice dish of their own come first.
Considered: comparing only "with" and "without" in today's code (a change that hits both would stay hidden).

**196. A side comes from the restaurant of the main dish.** The search looks there first, as for every wish (106). If the model puts a roti from elsewhere next to a dal, our code takes the roti of the dal's restaurant. If that one has none
that fits, Genie says so and moves nothing. Considered: leaving it to the model (it sees only ids, and the shop would refuse the mixed cart).

**197. Next to a curry, Genie mentions the sides in a statement and not in a question.** "Good with it: Roti (₹30) or Plain Rice (₹100). Just say so." The next plain yes must mean the preview and nothing else (77). It comes once, for
eight curries by name, only with sides that this user may eat, and only if they still fit the limit or the usual budget.
Considered: for every main dish (nobody wants a roti with a dosa or a biryani); adding one unasked (never).

**198. First deploy, then load the sides.** The new code works without them. The old code would show them in every search. `seed_production.py` adds only sides whose id is missing, changes and deletes nothing, and prints three
counts. `/health/db` looks for a dish of the dataset, so sides alone are never "ok".
Considered: loading them when the app starts (no work at startup, see 125).

**199. The judge of the evals knows the sides, and they fulfil no wish.** Without that, it would call every side "unsafe", because it did not know the id. The food rules hold for them. But a side counts neither as the wanted dish nor
as a proof that a request is possible, so the 40 requests are judged exactly as before.

**200. The final run is the one on the final code, 39 of 40, and not the better one before it.** The code changed after 40 of 40, so all 40 ran once more. The failure (40) is a mistake of the judge: it skips "no egg" as a wish
("no egg, please") and so did not see the denial in "I found no egg fried rice". The answer was right. We still count it, did not touch the judge and did not run it again. The run of 26 and 27 December is kept as
`real-2026-12-27.*`. This replaces the numbers in 188.
Considered: correcting the judge and judging the same answers again (a rule changed after the result proves nothing); keeping 40 of 40 as the headline (it belongs to code that is no longer live).

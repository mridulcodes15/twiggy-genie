# Architecture

How Twiggy Genie works, in about ten minutes. Numbers in brackets, like (20), are entries in [DECISIONS.md](DECISIONS.md), with the reasons and what else we considered.

1. [The big picture](#the-big-picture)
2. [How an order happens](#how-an-order-happens)
3. [Why the confirmation id lives in code](#why-the-confirmation-id-lives-in-code)
4. [How Genie decides to ask or to act](#how-genie-decides-to-ask-or-to-act)
5. [Ordering again](#ordering-again), [after a reload](#after-a-reload), [speaking](#speaking-with-genie)
6. [Enforced in code, or only asked in the prompt](#enforced-in-code-or-only-asked-in-the-prompt)
7. [Running it](#running-it), [evals](#evals)
8. [Data model](#data-model)
9. [Trade-offs](#trade-offs)
10. [Files](#files)

## The big picture

```mermaid
flowchart LR
    A[AI assistant] -->|/mcp, bearer token| M[MCP tools]
    W[Web app] -->|/api/chat| G[Genie]
    G -->|/mcp, the user's token| M
    G <--> L[Groq or Gemini]
    W -->|/api, buttons| R
    H[Any HTTP client] -->|/api, bearer token| R[REST routes]
    M --> F[Shop functions]
    R --> F
    F --> S[Safety rules]
    F --> D[(Postgres or SQLite)]
```

The server is one Python program. The web app in `frontend/` only shows what the server decided (95). Its files are in
[frontend/README.md](frontend/README.md). The MCP tools and the REST routes are two thin doors to the same functions, so a rule
is written once and holds for both (30).

## How an order happens

```mermaid
sequenceDiagram
    participant U as User
    participant A as Assistant
    participant S as Server
    A->>S: add_to_cart
    S-->>A: cart, or a refusal with the reason
    A->>S: preview_order
    S-->>A: total, delivery time, confirmation id (10 minutes)
    A->>U: Shall I order this?
    U->>A: Yes
    A->>S: place_order(id)
    alt up to Rs 2,000
        S-->>A: order placed
    else above Rs 2,000
        S-->>A: nothing ordered, second id
        A->>U: This is a large order. Are you sure?
        U->>A: Yes
        A->>S: place_order(second id)
        S-->>A: order placed
    end
```

`place_order` does all of this in one database transaction:

1. Lock the user, and load the profile again (21).
2. Claim the confirmation id with one UPDATE (20).
3. Check every dish, the restaurant and the city again.
4. Compare the cart, prices, address, location, diet and allergens with what was previewed (19, 105).
5. Save the order, empty the cart, and void the user's other ids (22).

If any step refuses, all of it is undone (23).

## Why the confirmation id lives in code

A prompt can say "always ask before ordering". A model follows that most of the time, and a dish description with hidden instructions, or a user in a hurry, can talk it out of it.
An order costs money. So the rule is not a sentence but a row in the database:

- **Only `preview_order` makes an id,** and `place_order` does nothing without one. An invented, expired, used or foreign id is refused, whoever calls.
- **The id stands for one exact order.** It is saved with a fingerprint of the cart, prices, address, location, diet and allergens. If one of them changes, the id is
  worthless, so what is ordered is what was shown (19, 105).
- **It works once.** One UPDATE claims it, so two calls at the same moment cannot order twice (20).
- **Genie's model never sees it.** The id stays on the server, and `place_order` is not among the model's tools; a call to it anyway is refused (76). Our own code orders, if
  the message is a plain yes **and** a preview was the last thing in this conversation (77). "Yes but make it two" is not a plain yes.
  "Ok" is not one either: it orders nothing, and Genie says so and asks again (168).
- **Above Rs 2,000** the first yes only gets a second preview with a second id (24, 80).

**The limit of this:** another MCP client gets the id from `preview_order` and could call `place_order` without asking its user. The server can insist on the two steps, but
it cannot see a person (24).

## How Genie decides to ask or to act

One message is one **turn**:

```mermaid
flowchart TD
    A[Message arrives] --> B{Plain yes AND an open preview?}
    B -- yes --> P[Our code calls place_order]
    B -- no --> K{"Can our code answer it, such as #quot;no#quot; or #quot;my usual#quot;?"}
    K -- yes --> K2[Our code answers, without a model]
    K -- no --> C[Close the preview. Ask the model]
    C --> D{Does it want tools?}
    D -- no --> E0{Was the last search empty?}
    E0 -- no --> E1{"Over the price limit, a wrong price, or a needless #quot;Want to add it?#quot;?"}
    E1 -- no --> E[Its text is the answer]
    E1 -- yes --> E3[Our code explains the limit, or the model answers once more]
    E0 -- yes --> E2[Our code says what was not found, and offers other dishes]
    D -- yes --> F[Call them over MCP]
    F --> H{Is a new preview open?}
    H -- no --> C2[Give the model the results] --> D
    H -- yes --> I[Our code shows the order and asks for the yes]
    P --> Q{Result}
    Q -- placed --> R[Done]
    Q -- above Rs 2,000 --> S[Nothing ordered. Ask a second time]
    Q -- something changed --> T[Nothing ordered. New preview]
```

**It acts whenever there is something to search for.** "Something spicy under ₹400" gets a dish and a preview, not a question. Nothing is ordered without a yes, so a wrong guess
costs one more message and no money (93).

**It asks one question only if**

- the message has nothing to search for ("order something"), or points at nothing ("make it two" with an empty cart). The model decides this. Or
- the wish needs another restaurant and would throw dishes out of the cart that the user did not mention. The model decides this too. Or
- a search found nothing. Then our code speaks and not the model: what was not found, and either the dish that is there without the price or time limit, or up to three
  other dishes. It never offers to relax a diet or an allergy (139). Or
- something would cost more than the user's limit. Our code says why and what it would cost, and asks "Shall I do it anyway?" (191). Or
- our code needs one answer: which old order is meant, whether it may replace a cart (178, 180), or how much "my budget" is, if the user never named one (170).

**Who does what in a turn**

- **The model** reads the wish, and picks search filters and a dish. Its tools are `search_restaurants`, `get_menu`, `set_cart`, `add_restriction`, `track_order` and
  `cancel_order`. The loop is `ask_model()` in `agent.py`, for at most 8 steps (87).
- **Our code** sorts the results (rating against time: 15 minutes count a little more than half a star, 185), builds the cart, shows the preview, says why this dish was picked, and warns when it takes over 60 minutes,
  with something quicker (107, 130).
- **`set_cart`** is ours and not from the MCP server. The model names the complete cart it wants. Our code compares it with the real cart and calls the MCP tools for the differences. If the
  shop refuses a dish, the old cart comes back (92).
- **No model at all** for a plain yes or no, "check my order", a yes to an open question (99, 109), meat or egg that does not fit the food choice (164), a try to loosen the food rules (163), and the warning when a new allergy makes an order on its way
  unsafe (146).
- **An old order** is found and put into the cart by our code, without a model (180). See [the next part](#ordering-again).
- **A swap** stays at the restaurant of the cart if it has a dish that fits (106). It brings another dish, not the same one in another size (151). "Less spicy" means at least one
  level below the dish that is replaced (91).
- **A price limit** holds until an order, until a new number, or until the user says something like "any price" (189).
- **A side** comes from the restaurant of the main dish (196). Next to a curry, Genie mentions what there is (197).
- **The usual budget** from the profile only gives a warning in the preview (17). It becomes a limit when the user says something like "within my budget" (150). Somebody who never named one gets no warning (170).

**The models** are tried in order: Groq, Gemini, a smaller Groq model (73). A limit or an error moves on to the next one, also within a turn. A model that failed rests for a while. If
all of them rest, Genie waits for up to 30 seconds, and only then apologises (75, 89).

## Ordering again

"My usual", "same as last time", "what I had on Friday", or the button **Order again** in "Your orders":

1. `which_order.py` finds the order that is meant, among this user's own orders. If several fit, Genie asks one question. If there are none, it says so (180).
2. The tool `order_again` checks the restaurant, the city, every dish, the diet and the allergies again. It fills the cart at today's prices, and names each new price and each dish that is left out (177).
3. If the cart is not empty, step 2 changes nothing, and Genie asks first (178).
4. Then comes the usual preview, and the usual yes. No part of this can order.

## After a reload

The page keeps the chat in the tab, for this user only, and forgets it at sign-out (182). The first message after a reload tells the server so. A yes then shows the preview again and orders nothing (183).

## Speaking with Genie

The browser turns speech into text and text into speech (153). `frontend/src/lib/voice.ts` uses both, and never at the same time, so Genie does not hear itself (155).
What was heard goes to `POST /api/chat` like a typed message, plus `confidence`: how sure the browser is, from 0 to 1. The rules for a plain yes are the same. A plain yes below 0.6, or of
unknown confidence, orders and cancels nothing: Genie shows a new preview and asks again (154). A client can lie about this number, but only about its own user's order.

## Enforced in code, or only asked in the prompt

**Enforced in code.** These hold for Genie, for the web page and for every other MCP client, whatever a model says:

| Rule | How |
|---|---|
| No dish with the user's allergen, none against the diet | `dish_allowed()` in `rules.py` runs in search, cart, preview and order. The menu marks such dishes (1) |
| An allergy that the data does not know | Every dish is refused (2) |
| No order without a valid, unexpired confirmation id | See above (20) |
| A second confirmation above Rs 2,000 | `place_order` answers with a second id and orders nothing (24) |
| Closed restaurants take no orders | Checked in cart, preview and order |
| Food rules only get stricter by chat | `add_restriction` can only add (103). It also names the orders on their way that no longer fit (146) |
| Instructions hidden in descriptions reach no model | Descriptions are never returned by any tool (6) |
| Each cart and order belongs to one user | The user comes only from the token. Other people's ids look like they do not exist (25, 31) |
| The address does not come from a chat | No tool has an input for it (26) |

**Enforced in code, for Genie only:** a plain yes before every order (76, 77), a second question after a spoken yes that was hard to hear (154), a price limit like "under ₹400" or "within my budget" read from the user's own message (94, 150) and lifted only by it (189), no other price than the cart's in Genie's sentences (190), clear sentences like "allergic to
peanuts" found without the model (104), the words after an empty search (139), and no cancelled order unless the user wrote "cancel" or said yes to that question (147).

**Only asked in the prompt.** No code guarantees these:

- asking or acting as described above, and choosing the dish that fits the wish best;
- naming only real dishes in the model's own sentences. The preview card is always built from the database;
- noticing an allergy in unusual words ("milk makes me ill"). An allergy in the profile is always enforced;
- staying within the usual budget over MCP. The search returns it and the preview warns, but nothing is refused (149);
- treating tool results as data. If a model obeyed an injected text anyway, it has no tool that orders or changes an address.

## Running it

- **Status without a background job.** It is calculated from the time on each read (27), so a restart loses nothing.
- **No memory between MCP calls** (32), so there can be several servers.
- **On Vercel.** One Python function in Singapore for `/health`, `/api` and `/mcp`, and a second project for the web page (123). Copies
  of the function start and stop as needed, so nothing important lives in memory. Starting one does not touch the database (125).
- **Few connections.** Each copy uses at most 5, because Neon's direct address allows only about 105 (126).
- **The chat stream** goes straight from the function to the browser (128, 129).
- **Database.** Postgres when deployed, SQLite on a laptop. The tests run on both (35, 37).

## Evals

`python -m evals.run` starts the real server on a new SQLite file and plays a user: the sentence of an intent, then "yes" to the preview. The judge is code. It reads the cart and the
order from the database and the raw files in `data/`. It does not use our own safety rules, so it can catch a mistake in them (134).

17 of the 40 intents ask for something that the user's city does not have. Genie passes those if it says so (135). Our own sides fulfil no wish (199). `evals/proof.py` proves each one from the raw files alone, without
our search, ranking, radius or delivery times (142). Results: [README](README.md#eval-results), and the [full report](evals/results/real.md).

## Data model

```mermaid
erDiagram
    users ||--o{ api_tokens : "logs in with"
    users ||--o{ cart_items : "has in the cart"
    users ||--o{ confirmations : "gets from a preview"
    users ||--o{ orders : places
    users ||--o{ conversations : "chats in"
    users ||--o| chat_usage : "is counted in"
    restaurants ||--o{ dishes : offers
    restaurants ||--o{ orders : cooks
    dishes ||--o{ cart_items : "is in"
    dishes ||--o{ order_items : "was bought as"
    orders ||--|{ order_items : contains
```

| Table | Main fields | Good to know |
|---|---|---|
| `users` | id, email, password_hash, diet, allergens, city, address, budget, latitude, longitude, demo_since | Email and password are empty for demo and test users. The location is optional |
| `api_tokens` | token_hash, user_id, expires_at | Only a hash of the token is saved |
| `restaurants` | id (R001), name, city, cuisine, lat, lng, rating, is_open, price_band, description | From the dataset, never changed. The description is stored, but no tool or route returns it (6) |
| `dishes` | id (D0001), restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, price, prep_minutes, rating | Also from the dataset. Our own sides are rows here too, with ids from S0001. They count for no ranking (193 to 195) |
| `cart_items` | user_id, dish_id, quantity | One row for each dish. No price here, so a cart always has today's |
| `confirmations` | id, user_id, purpose, cart_fingerprint, total, expires_at, used_at | The one-time ids that allow an order (20) |
| `orders` | id, user_id, restaurant_id, status, total, delivery_city, delivery_address, placed_at, prep_minutes, eta_minutes | Only PLACED or CANCELLED is stored. The steps in between come from the time (27) |
| `order_items` | order_id, dish_id, name, unit_price, quantity | A copy of the name and price of that moment |
| `conversations` | user_id + id, history, preview, order_id, busy_until | What Genie remembers, and the preview that waits for a yes (84) |
| `chat_usage` | user_id, messages | How many messages a demo user has sent |

- **Everything personal has a `user_id`,** and it always comes from the token, never from a request (31).
- **A cart has no table of its own.** It is the user's rows in `cart_items`. The code makes sure that they are all from one restaurant (13).
- **A confirmation does not point to an order.** It holds a fingerprint of the cart that was shown, and works only while the cart is still the same (19).

The tables are defined in [app/models.py](app/models.py).

## Trade-offs

| We chose | What we gained | What we gave up |
|---|---|---|
| One Python program for the API, MCP and Genie (30, 81) | Each rule is written once and holds everywhere | The parts can't be deployed or scaled one by one |
| Our code places the order, not the model (76) | No model can order by mistake or be talked into it | Only a plain yes works. "Ok" gets the question once more (168) |
| Our own small agent loop, no framework (74) | We can read and explain every step | Retries, limits and switching models are our own work |
| Fixed code for limits, yes and no, and old orders (94, 180) | The same answer every time, without a model | It knows a list of wordings, and an unusual one goes to the model |
| Free models, three in a row (73, 75) | No cost, and another one takes over at a limit | About a hundred messages per day from the best one, then smaller models |
| Order status worked out from the clock (27) | No background job that can fail | No event when a status changes, so the page asks every 3 seconds |
| MCP without sessions (32) | Restarts and several servers cause no trouble | The server can't send news to a client by itself |
| Straight-line distance to a shared location or the city centre (11, 66, 116) | No map service, and no address leaves the server | Delivery times are estimates, and the typed address does not count |
| An unknown allergy blocks every dish (2) | Never a wrong "safe" | Somebody allergic to sesame can't order anything |
| The browser's own speech engine (153) | No cost, and no sound on our server | Quality depends on the browser, and some have none |
| Tables made by one command, no migration tool (72, 125) | The app starts fast, and nothing changes by surprise | A changed column needs work by hand |
| Our own sides in the same table (193) | Curries can come with bread or rice, without new tables | A full menu has up to three dishes that are not in the dataset |

## Files

| File | Job |
|---|---|
| `app/main.py` | Starts everything: routes, CORS, health checks, `/mcp` |
| `app/settings.py` | Reads the environment variables |
| `app/db.py`, `app/models.py` | Database connection and tables |
| `app/seed.py` | Creates the tables, checks and loads `data/`. Only by command, never when the app starts (125) |
| `app/auth.py` | Passwords and bearer tokens |
| `app/rules.py` | May this user eat this dish? |
| `app/restrictions.py` | Makes the food rules stricter, never looser |
| `app/eta.py` | Delivery time |
| `app/catalogue.py` | Search and menus |
| `app/sides.py` | What a side is, and the words that ask for one. `scripts/make_sides.py` writes `data/sides.json` |
| `app/suggestions.py` | What to tap in an empty chat, if it finds something for this user |
| `app/cart.py` | Cart, and the per-user lock |
| `app/profile.py` | The two answers of a new user, and later changes by the user's own tap. The only place that can loosen the rules, next to `PUT /api/me` |
| `app/food_choice.py` | Genie's words for a wish outside the food choice, and for a message that tries to loosen it |
| `app/location.py` | The user's optional location |
| `app/demo.py`, `app/limits.py` | Demo sessions, their cleanup, and the limit per IP address |
| `app/orders.py` | Preview, place, track, cancel |
| `app/past_orders.py` | The list of old orders, and "order again" |
| `app/which_order.py` | Which old order is meant by "my usual" or "on Friday" |
| `app/simulator.py`, `app/clock.py` | Order status from the time that has passed |
| `app/mcp_server.py` | The twelve MCP tools: the eight required ones, and four of our own |
| `app/chat.py` | `POST /api/chat`: limits, saved conversations, the event stream |
| `app/agent.py` | Genie: the tool-calling loop, and the code that orders after a yes |
| `app/agent_tools.py` | The MCP client, and short wordings of tool results |
| `app/llm.py` | One adapter each for Groq and Gemini, and the switch between them |
| `app/practice.py` | Practice mode: keywords instead of a model, on a laptop only |
| `app/money.py` | Amounts as people in India write them, such as ₹1,364 |
| `app/schemas.py` | Shapes of all inputs and outputs |
| `evals/` | Runs the sample intents (`run.py`), decides if Genie did its job (`judge.py`), proves which ones are impossible (`proof.py`), writes the report (`report.py`) |

What does not work yet is in the [README](README.md#known-limits).

# Architecture

A first version, written from [DECISIONS.md](DECISIONS.md). Numbers in brackets, like (20), are entries there.
The deployment is prepared for Vercel.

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

## The files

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
| `app/suggestions.py` | What to tap in an empty chat, if it finds something for this user |
| `app/cart.py` | Cart, and the per-user lock |
| `app/location.py` | The user's optional location |
| `app/demo.py`, `app/limits.py` | Demo sessions, their cleanup, and the limit per IP address |
| `app/orders.py` | Preview, place, track, cancel |
| `app/simulator.py`, `app/clock.py` | Order status from the time that has passed |
| `app/mcp_server.py` | The ten MCP tools |
| `app/chat.py` | `POST /api/chat`: limits, saved conversations, the event stream |
| `app/agent.py` | Genie: the tool-calling loop, and the code that orders after a yes |
| `app/agent_tools.py` | The MCP client, and short wordings of tool results |
| `app/llm.py` | One adapter each for Groq and Gemini, and the switch between them |
| `app/practice.py` | Practice mode: keywords instead of a model, on a laptop only |
| `app/schemas.py` | Shapes of all inputs and outputs |
| `evals/run.py`, `evals/judge.py`, `evals/report.py` | Runs the sample intents, decides if Genie did its job, writes the report (133 to 138) |

## The tables

- `restaurants`, `dishes`: the dataset with its own ids. Read-only after loading.
- `users`, `api_tokens`: profiles, and hashes of tokens.
- `cart_items`: one row per dish in a user's cart.
- `confirmations`: one-time ids that allow an order.
- `orders`, `order_items`: what was bought, with the names and prices of that moment.
- `conversations`: what Genie remembers, and the preview that waits for a yes. The key is user and conversation id (84).
- `chat_usage`: how many messages a demo user has sent.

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

## Genie, step by step

One message is one **turn**. `chat.py` checks the token and the limits, loads the conversation, and starts the turn.

```mermaid
flowchart TD
    A[Message arrives] --> B{Plain yes AND an open preview?}
    B -- yes --> P[Our code calls place_order]
    B -- no --> C[Close the preview. Ask the model]
    C --> D{Does it want tools?}
    D -- no --> E[Its text is the answer]
    D -- yes --> F[Call them over MCP]
    F --> H{Is a new preview open?}
    H -- no --> C2[Give the model the results] --> D
    H -- yes --> I[Our code shows the order and asks for the yes]
    P --> Q{Result}
    Q -- placed --> R[Done]
    Q -- above Rs 2,000 --> S[Nothing ordered. Ask a second time]
    Q -- something changed --> T[Nothing ordered. New preview]
```

**The model never orders.** Its tools are `search_restaurants`, `get_menu`, `set_cart`, `add_restriction`, `track_order` and `cancel_order`.
`place_order` is not in its list, and a call to it anyway is refused (76). An order needs all of this:

1. A preview was the last thing in this conversation (77). The confirmation id is on the server, and neither the model nor the
   chat events show it.
2. The whole message is a plain yes. "Yes but make it two" is not.
3. Cart, prices, address, location and food rules are still what was previewed. `place_order` checks this in the database (19).
4. Above Rs 2,000: a second preview card and a second plain yes, with a second id (24, 80).

**The loop** is `ask_model()` in `agent.py`. It sends the instructions, the current facts (diet, allergens, city, cart) and
the recent conversation. It runs the tools that the model asks for, and repeats, for at most 8 steps (87).

**`set_cart`** is the one tool that is ours and not from the MCP server. The model names the complete cart it wants. Our code
compares it with the real cart, calls the MCP tools `update_cart` and `add_to_cart` for the differences, and then
`preview_order`. If the shop refuses a dish, the old cart comes back (92).

**When Genie asks, and when it acts.** It asks ONE question only if

- a search found nothing. Then our code says what was not found, and offers the dish that is there without the limits, or up to three
  other dishes. It never offers to relax the diet or an allergen (139). Or
- the request is open in a way that changes the order: nothing to search for ("order something"), or it points at nothing
  ("make it two" with an empty cart).

In all other cases it acts: it searches, takes the best match by rating and delivery time, and shows the preview. Our code writes one line about the pick
from the dish data, and that it took one portion if no number was said (107). So
"something spicy under ₹400" gets a dish and not a question. Nothing is ordered without a yes, so a wrong guess costs one more
message and no money (93).

**Spice.** The dataset has levels 0 to 5. Spicy means 4 or more, mild means 1 or less. "Less spicy" means at least one level below the
dish that is being replaced (91).

**A stated allergy or stricter diet** goes into the profile before anything else happens, and closes the open preview. Our code finds
clear wordings like "allergic to peanuts" itself, and the model handles the rest (103, 104).

**A swap stays at the restaurant** of the cart if it has a dish that fits. Only otherwise Genie moves, and says so with the new delivery
time (106).

**Messages that need no model** (`simple_answer()` in `agent.py`): a plain yes or no to an open preview, "check my order" (99), and a yes or
no to an open question like "Would you like something else?", which gets three dishes by name (109).

**Which dish comes first** is rating minus a fiftieth of the minutes (117). Same-named dishes are one line with options (119).
Restaurants come by how many different dishes the user can have there (118). Every preview above 60 minutes says so and
names something quicker, first from the same restaurant (130).
If nothing is spicy enough, the spiciest dishes there are come instead, and Genie says so (110).

**The models** are tried in order: Groq, Gemini, a smaller Groq model (73). A limit or an error moves on to the next one, also
within a turn. A model that failed rests for a while: as long as the provider says after a limit, 5 seconds after a breakdown. If all
of them rest, Genie waits for the first one, for up to 30 seconds. Only then does the user see an apology. Every attempt and every
skipped model is in the server log (75, 89).

**Injected text** meets three walls. Descriptions never leave the database (6). Tool results are marked as data in the
instructions. And if a model obeyed one anyway, it has no tool that orders or changes an address.

What only the instructions ask of the model, and no code guarantees: asking or acting as described above, naming only real dishes in its own sentences, and noticing an allergy
or diet in an unusual wording ("milk makes me ill"). The preview card is always built from the
database, and our code reads a price limit like "under ₹400" from the user's message itself (94).

## What keeps it safe

| Danger | Protection |
|---|---|
| Unsafe dish | `dish_allowed()` runs in search, menu, cart, preview and order (1) |
| Somebody talks an assistant out of an allergy | `add_restriction` can only add (103) |
| Practice mode on the live site | The server does not start (101) |
| Allergen that the data does not cover | Everything is refused (2) |
| Instructions hidden in descriptions | Descriptions are never returned (6) |
| Genie orders without asking | The model has no such tool; our code needs a plain yes (76) |
| Another MCP client orders without asking | Only the one-time ids, see "Known limits" (24) |
| Two calls at once | Atomic claim and per-user lock (20, 21) |
| Another user's data | The user comes only from the token; other ids look like they do not exist (25, 31) |
| A changed delivery address | There is no input for it (26) |

## Running it

- **Status without a background job.** It is calculated from the time on each read (27), so a restart loses nothing.
- **No memory between MCP calls** (32), so there can be several servers.
- **On Vercel.** One Python function in Singapore for `/health`, `/api` and `/mcp`, and a second project for the web page (123). Copies
  of the function start and stop as needed, so nothing important lives in memory. Starting one does not touch the database (125).
- **Few connections.** Each copy uses at most 5, because Neon's direct address allows only about 105 (126).
- **The chat stream** goes straight from the function to the browser (128, 129).
- **Database.** Postgres when deployed, SQLite on a laptop. The tests run on both (35, 37).

## Evals

`python -m evals.run` starts the real server on a new SQLite file and plays a user: the sentence of an intent, then "yes" to the preview. The judge is
code. It reads the cart and the order from the database, and the raw files in `data/`, and it does not use our own safety rules, so it can catch a
mistake in them (134). 17 of the 40 intents ask for something that no open restaurant in that city has. Genie passes those if it says so (135).
Results: [evals/results/real.md](evals/results/real.md).

## Known limits

- **Other MCP clients are protected only by the confirmation id.** The rule about a real yes lives in Genie. Somebody who
  connects another assistant to `/mcp` gets a server that insists on preview, then order, and on two ids above Rs 2,000. It cannot
  see whether a person was asked: that assistant could call both tools by itself (24).
- On the free plans Genie can handle only a few dozen messages per day, for all users together (73).
- The limits per IP address are counted in memory: a restart resets them, and each copy of the app counts for itself (60).
- Without a shared location, delivery time starts at the city centre (11, 66).
- A misspelled dish name finds nothing (8).
- The seed command creates tables, but never changes one. A later change to a table needs a migration tool or a new database.
- Demo sessions, chat messages and test tokens are limited per IP address (60, 127). Other requests are not.

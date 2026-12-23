# Architecture

A first version, written from [DECISIONS.md](DECISIONS.md). Numbers in brackets, like (20), are entries there.
The web app (stage 4) and the evals (stage 5) are not built yet.

## The big picture

```mermaid
flowchart LR
    A[AI assistant] -->|/mcp, bearer token| M[MCP tools]
    W[Web app, stage 4] -->|/mcp, bearer token| M
    H[Any HTTP client] -->|/api, bearer token| R[REST routes]
    M --> F[Shop functions]
    R --> F
    F --> S[Safety rules]
    F --> D[(Postgres or SQLite)]
```

It is one Python program. The MCP tools and the REST routes are two thin doors to the same functions, so a rule
is written once and holds for both (30).

## The files

| File | Job |
|---|---|
| `app/main.py` | Starts everything: routes, CORS, health checks, `/mcp` |
| `app/settings.py` | Reads the environment variables |
| `app/db.py`, `app/models.py` | Database connection and tables |
| `app/seed.py` | Checks and loads `data/` on the first start |
| `app/auth.py` | Passwords and bearer tokens |
| `app/rules.py` | May this user eat this dish? |
| `app/eta.py` | Delivery time |
| `app/catalogue.py` | Search and menus |
| `app/cart.py` | Cart, and the per-user lock |
| `app/location.py` | The user's optional location |
| `app/demo.py`, `app/limits.py` | Demo sessions, their cleanup, and the limit per IP address |
| `app/orders.py` | Preview, place, track, cancel |
| `app/simulator.py`, `app/clock.py` | Order status from the time that has passed |
| `app/mcp_server.py` | The eight MCP tools |
| `app/schemas.py` | Shapes of all inputs and outputs |

## The tables

- `restaurants`, `dishes`: the dataset with its own ids. Read-only after loading.
- `users`, `api_tokens`: profiles, and hashes of tokens.
- `cart_items`: one row per dish in a user's cart.
- `confirmations`: one-time ids that allow an order.
- `orders`, `order_items`: what was bought, with the names and prices of that moment.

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
3. Compare the cart, prices, address and location with what was previewed (19).
4. Check every dish, the restaurant and the city again.
5. Save the order, empty the cart, and void the user's other ids (22).

If any step refuses, all of it is undone (23).

## What keeps it safe

| Danger | Protection |
|---|---|
| Unsafe dish | `dish_allowed()` runs in search, menu, cart, preview and order (1) |
| Allergen that the data does not cover | Everything is refused (2) |
| Instructions hidden in descriptions | Descriptions are never returned (6) |
| A model orders without asking | One-time id, and a second one above Rs 2,000 (24) |
| Two calls at once | Atomic claim and per-user lock (20, 21) |
| Another user's data | The user comes only from the token; other ids look like they do not exist (25, 31) |
| A changed delivery address | There is no input for it (26) |

## Running it

- **Status without a background job.** It is calculated from the time on each read (27), so a restart loses nothing.
- **No memory between MCP calls** (32), so there can be several servers.
- **Database.** Postgres when deployed, SQLite on a laptop. The tests run on both (35, 37).

## Known limits

- The server cannot see whether a person really said yes. The web app must enforce that (24).
- Without a shared location, delivery time starts at the city centre (11, 66).
- A misspelled dish name finds nothing (8).
- Tables are created at startup, but never changed. A later change to a table needs a migration tool or a new database.
- Only demo sessions are limited per IP address (60). Test tokens and other requests are not.

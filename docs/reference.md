# Reference

Details that the [README](../README.md) leaves out.

## Settings

Settings are environment variables. For local use, copy `.env.example` to `.env`.

| Name | Meaning | When empty |
|---|---|---|
| `DATABASE_URL` | Postgres address, `postgres://` or `postgresql://` | a local SQLite file, `twiggy.db` |
| `TEST_DATABASE_URL` | a separate Postgres for `pytest --postgres` | those tests cannot run |
| `ALLOWED_ORIGINS` | web pages on other domains that may call us, separated by commas | no other pages. Pages on localhost may call us only while the app is not on a host |
| `PROXY_COUNT` | how many proxies the host puts in front of the app, for the limits per IP address | 1, right for Vercel |
| `GENIE_FAKE_MODEL` | `1` for practice mode. The server refuses to start with it if it looks like production | the real models |
| `SIMULATOR_SPEED` | how fast orders move; 60 means one second counts as a minute | 1, real time |

If `.env` holds your real `DATABASE_URL`, the local server uses that real database.
Leave it empty while developing.

**After an update:** if the server log says `no such column` or `has no column named`, the tables have changed. Stop it, delete `twiggy.db` and start
again (`python -m app.seed` or `scripts\dev.ps1`). The file is made anew, and local accounts in it are lost.

## Demo sessions

`POST /api/demo/session` with `{"diet": "veg", "allergens": ["peanut"], "city": "Mumbai"}` creates a demo user and
returns a token for 24 hours. `diet` is `nonveg`, `veg`, `jain` or `eggetarian`, and `allergens` may be left out. Instead of `city` you can send
`"location": {"latitude": 19.07, "longitude": 72.88}`, and the nearest city is taken. Neither has a default: anything missing or unknown is a 422.
At most 20 per hour from one IP address. Older demo users are deleted whenever a new one starts.

## Sign-up

`POST /api/signup` takes the same fields, with `email` and `password`. `POST /api/signup/check` with `{"email": "..."}` says before that whether the email is free: 204, or 409 if it has an account.
Together they can be called 40 times per hour from one IP address.

## Location

`PUT /api/me/location` with `{"latitude": 18.52, "longitude": 73.86}` picks the nearest city and makes delivery times more
exact. `DELETE /api/me/location` removes it. Both are optional.

## Stricter food rules

`POST /api/me/restrictions` with `{"allergens": ["peanut"], "diet": "veg"}` adds allergens or a stricter diet, never anything looser.
The MCP tool `add_restriction` does the same. The answer names what no longer fits: `cart_problems`, and `unsafe_orders` for orders on their way.

## Changing the food choice or the city

`PATCH /api/me` changes only what you send: `diet`, `city`, `address`, `budget`, `add_allergens` and `remove_allergens`. A new city clears the address and the
location. This is what the buttons at the top of the web page use. It can also loosen the food rules, so no MCP tool leads here. `PUT /api/me` replaces the whole profile.

What each city has for each food choice, without allergies, as open restaurants / dishes that this user may order:

| City | Non-veg | Veg | Jain | Eggetarian |
|---|---|---|---|---|
| Bengaluru | 18 / 450 | 18 / 358 | 12 / 140 | 18 / 394 |
| Mumbai | 18 / 450 | 15 / 258 | 8 / 114 | 15 / 283 |
| Delhi | 18 / 450 | 16 / 308 | 8 / 82 | 16 / 338 |
| Hyderabad | 19 / 475 | 14 / 245 | 10 / 146 | 14 / 265 |
| Chennai | 19 / 475 | 15 / 258 | 9 / 130 | 15 / 287 |
| Pune | 19 / 475 | 19 / 365 | 10 / 113 | 19 / 405 |

## The usual budget

It is part of the profile. With a test token it is 500 rupees for one whole order if nothing else is set. Somebody who signs up or starts the demo is not asked, so it is 0:
"never named one", and there is no warning until they set it in the profile. `search_restaurants` returns it as `usual_budget`, because an MCP client cannot see the profile.
`preview_order` returns a `budget_warning` above it. Nothing is refused for it. For a hard limit, call `preview_order` with `max_total`.

## Past orders

`GET /api/orders` answers `{"orders": [...]}`: the user's latest 30 orders with their status, the newest first. The MCP tool is `list_orders`.

`POST /api/orders/{id}/again` with `{"replace_cart": false}` puts one of them into the cart at today's prices. It orders nothing. The MCP tool is `order_again`. The answer:

- `added`: false if the cart is not empty. Then nothing has changed: ask the user, and send `replace_cart: true` if they agree.
- `changes`: sentences about new prices and dishes that are left out. `cart`: the cart as it is now.
- 409 if nothing of it is possible: the restaurant is closed or in another city, or no dish is left. The cart stays as it was.

## The list of restaurants

`GET /api/restaurants?sort=best_match` puts well rated and quick places first. Without `sort`, places with more fitting dishes come first, as in `search_restaurants`.
`typical_price` is the middle price of the dishes that this user can have there.

## Sides

Roti, Plain Rice and Jeera Rice are ours and not from the dataset (`data/sides.json`, ids from S0001). `get_menu` lists them at the end, unless a spice filter is set.
`search_restaurants` finds them only if `dish` is roti, chapati, plain rice, jeera rice, rice or chawal. They count in `matching_dishes` and `dishes` of such a search. They do not
count for `choice`, and for `price_from`, `typical_price`, `eta_minutes` and the order of the places only where nothing else was found. The cart, the food rules and orders treat them like any dish.

## Suggestions

`GET /api/suggestions` returns up to four example messages for an empty chat. Each finds something for this user.

## The chat endpoint

`POST /api/chat`. [chat-events.md](chat-events.md) describes what it sends. To watch one real conversation in the terminal, with a key in `.env`:

```powershell
.venv\Scripts\python scripts\live_chat.py
```

It also prints every model that was asked, skipped or failed. In the app, these lines are only in the server log. The free plan of Groq allows
100 requests per day for each model, and one message needs 1 to 3 of them.

## Options of the evals

`python -m evals.run` runs what is not done yet, and stops when today's free quota is used up. The same command goes on later.

| Option | Meaning |
|---|---|
| `--limit 3` | at most 3 requests |
| `--practice` | the scripted model, to try the evals without quota. Its results are kept apart |
| `--again 5,6 --note "what was changed"` | run these once more. The old runs stay |
| `--report` | only write the report again |

To start from zero, move `evals/results/real.jsonl` away.

## Limits per hour and IP address

1,000 test tokens, 20 demo sessions, 40 sign-ups and email checks together, 60 chat messages. Each running copy of the app counts for itself.

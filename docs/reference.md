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

`POST /api/demo/session` with `{"preset": "veg-mumbai"}` (or `jain-pune`, `nonveg-hyderabad`) creates a demo user and
returns a token for 24 hours. At most 20 per hour from one IP address. Older demo users are deleted whenever a new one starts.

## Location

`PUT /api/me/location` with `{"latitude": 18.52, "longitude": 73.86}` picks the nearest city and makes delivery times more
exact. `DELETE /api/me/location` removes it. Both are optional.

## Stricter food rules

`POST /api/me/restrictions` with `{"allergens": ["peanut"], "diet": "veg"}` adds allergens or a stricter diet, never anything looser.
The MCP tool `add_restriction` does the same. The answer names what no longer fits: `cart_problems`, and `unsafe_orders` for orders on their way.
To loosen something, change the profile with `PUT /api/me`.

## The usual budget

It is part of the profile, 500 rupees for one whole order if nothing else is set. `search_restaurants` returns it as `usual_budget`, because an MCP client cannot see the profile.
`preview_order` returns a `budget_warning` above it. Nothing is refused for it. For a hard limit, call `preview_order` with `max_total`.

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

1,000 test tokens, 20 demo sessions, 60 chat messages. Each running copy of the app counts for itself.

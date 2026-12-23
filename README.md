# Twiggy Genie

Order food by chatting with Genie on the web, or from any AI assistant over MCP. Work in progress: the evals and the
deployment are next.

- How it is built: [ARCHITECTURE.md](ARCHITECTURE.md)
- Why it is built that way: [DECISIONS.md](DECISIONS.md)

## Run the whole app

You need Python 3.11 or newer and Node.js 20.9 or newer. Do the first three commands of "Only the backend" once. Then, on Windows:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 -Practice
```

Open http://localhost:3000 and press **Try the demo**. Ctrl+C stops everything.

- With `-Practice`, a simple keyword matcher stands in for the language model. Tools, rules and orders are real, and it uses no quota.
- Without it, the real models answer. They need a key in `.env`, see [Genie](#genie).
- The script always uses the local SQLite file. An order moves 12 times faster than in real life.

By hand, in two terminals:

```powershell
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

```powershell
npm --prefix frontend run dev
```

For practice mode by hand, run `$env:GENIE_FAKE_MODEL = "1"` before the first one. By hand, the database in `.env` is used, and
practice mode refuses to start if that is Postgres.

## Only the backend

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The first start creates the tables and loads 120 restaurants and 3,000 dishes from `data/`.

- API docs: http://127.0.0.1:8000/docs
- MCP server: http://127.0.0.1:8000/mcp
- Health: `/health` (is the server up?) and `/health/db` (is the database reachable too?)

### Settings

Settings are environment variables. For local use, copy `.env.example` to `.env`.

| Name | Meaning | When empty |
|---|---|---|
| `DATABASE_URL` | Postgres address, `postgres://` or `postgresql://` | a local SQLite file, `twiggy.db` |
| `TEST_DATABASE_URL` | a separate Postgres for `pytest --postgres` | those tests cannot run |
| `ALLOWED_ORIGINS` | web apps on other domains that may call us, separated by commas | only pages on localhost |
| `PROXY_COUNT` | how many proxies the host puts in front of the app, for the demo limit | 1 |
| `GENIE_FAKE_MODEL` | `1` for practice mode. The server refuses to start with it if it looks like production | the real models |
| `SIMULATOR_SPEED` | how fast orders move; 60 means one second counts as a minute | 1, real time |

If `.env` holds your real `DATABASE_URL`, the local server uses that real database.
Leave it empty while developing.

**After an update:** if the server log says `no such column` or `has no column named`, the tables have changed. Stop it, delete `twiggy.db` and start
again. The file is made anew, and local accounts in it are lost.

## Demo sessions

`POST /api/demo/session` with `{"preset": "veg-mumbai"}` (or `jain-pune`, `nonveg-hyderabad`) creates a demo user and
returns a token for 24 hours. At most 20 per hour from one IP address. Older demo users are deleted whenever a new one starts.

## Location

`PUT /api/me/location` with `{"latitude": 18.52, "longitude": 73.86}` picks the nearest city and makes delivery times more
exact. `DELETE /api/me/location` removes it. Both are optional.

## Stricter food rules

`POST /api/me/restrictions` with `{"allergens": ["peanut"], "diet": "veg"}` adds allergens or a stricter diet, never anything looser.
The MCP tool `add_restriction` does the same. To loosen something, change the profile with `PUT /api/me`.

## Suggestions

`GET /api/suggestions` returns up to four example messages for an empty chat. Each finds something for this user.

## Genie

Put a `GROQ_API_KEY` or a `GEMINI_API_KEY` in `.env`, better both. Then watch one real conversation:

```
python scripts/live_chat.py
```

The endpoint is `POST /api/chat`. [docs/chat-events.md](docs/chat-events.md) describes what it sends. The free plan of Groq allows
100 requests per day for each model, and one message needs 1 to 3 of them. The script also prints every model that was asked,
skipped or failed. In the app, these lines are only in the server log.

## Get a test token

`POST /api/eval/token` creates a new user with the profile you send and returns their token. No login needed.

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Mumbai","budget":500}'
```

In PowerShell:

```powershell
$body = '{"diet":"veg","allergens":["peanuts"],"city":"Mumbai","budget":500}'
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType application/json -Body $body).token
```

| Field | Values |
|---|---|
| `diet` | required: `veg`, `jain`, `eggetarian` or `nonveg` |
| `city` | required: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune |
| `allergens` | optional list, such as `["peanuts", "dairy"]` |
| `budget` | optional, in rupees; 500 if left out |
| `address` | optional |

Send the token with every call, to the API and to `/mcp`: `Authorization: Bearer <token>`. It works for 90 days.

## Connect MCP Inspector

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) is a web page for trying out MCP servers.
You need Node.js, the server running, and a test token. Put your token in place of `YOUR_TOKEN`:

```bash
npx @modelcontextprotocol/inspector --web --transport http --server-url http://127.0.0.1:8000/mcp --header "Authorization: Bearer YOUR_TOKEN"
```

1. Open the address it prints (it contains Inspector's own token, which is not yours).
2. Turn on the switch next to the server. It should say **Connected**.
3. Open **Tools** and try `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order`, then `place_order`
   with the `confirmation_id` from the preview.

Without the web page:

```bash
npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http --header "Authorization: Bearer YOUR_TOKEN" --method tools/list
```

A 401 means that the token is missing, wrong or expired.

## Tests

```bash
pytest               # on a temporary SQLite file
pytest --postgres    # on TEST_DATABASE_URL, in a temporary schema that is deleted at the end
```

The Postgres run takes several minutes when the database is far away. Run it before each deployment:
some locking mistakes only show up there.

## Start on a server

The host must set `PORT`. The command is also in `Procfile`:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT --forwarded-allow-ips="*"
```

Set `DATABASE_URL`, and `ALLOWED_ORIGINS` once the web app has an address. Use Neon's direct address (without
`-pooler`), which is the one that was tested. Choose a server in the same region as the database: every call
makes several queries, one after another. Point the host's health check at `/health`.

Check `PROXY_COUNT` for your host. Too low, and all visitors share one demo limit. Too high, and the limit can be avoided.

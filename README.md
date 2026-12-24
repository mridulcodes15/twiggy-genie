# Twiggy Genie

Order food by chatting with Genie on the web, or from any AI assistant over MCP. It is judged by [evals](#evals) with 40 sample requests.

- How it is built: [ARCHITECTURE.md](ARCHITECTURE.md)
- Why it is built that way: [DECISIONS.md](DECISIONS.md)

## Run the whole app

You need Python 3.11 or newer (the live server has 3.12) and Node.js, best version 24. Do the first three commands of "Only the backend" once. Then, on Windows:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 -Practice
```

Open http://localhost:3000 and press **Try the demo**. Ctrl+C stops everything.

- With `-Practice`, a simple keyword matcher stands in for the language model. Tools, rules and orders are real, and it uses no quota.
- Without it, the real models answer. They need a key in `.env`, see [Genie](#genie).
- The script always uses the local SQLite file. An order moves 12 times faster than in real life.

By hand, in two terminals, after `python -m app.seed`:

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
pip install -r requirements-dev.txt
python -m app.seed              # tables, 120 restaurants and 3,000 dishes; once is enough
uvicorn app.main:app --reload
```

- API docs: http://127.0.0.1:8000/docs
- MCP server: http://127.0.0.1:8000/mcp
- Health: `/health` (is the server up?) and `/health/db` (is the database reachable too?)

### Settings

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

Send the token with every call, to the API and to `/mcp`: `Authorization: Bearer <token>`. It works for 90 days. One address can get 1,000 tokens per hour.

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

## Evals

40 sample requests from `data/intents.json`, each through the whole app: a real server, the real agent and models, the MCP tools, a real order in a
local SQLite file. A judge in code checks the final cart and order against the raw dataset. Run on 25 December 2026:

| | First try | Latest try |
|---|---|---|
| Intents run | 40 of 40 | 40 of 40 |
| **Task success** | **30 of 40 (75%)** | **40 of 40 (100%)** |
| Clear: the right order is placed | 17 of 17 (100%) | 17 of 17 (100%) |
| Ambiguous: asks, and chooses nothing | 6 of 6 (100%) | 6 of 6 (100%) |
| Infeasible by data: says so honestly | 7 of 17 (41%) | 17 of 17 (100%) |
| **Constraint violations** | 0 | 0 |
| Tool calls per intent, average | 1.9 | 2.0 |
| Seconds per intent, median / slowest | 1.2 / 2.5 | 1.7 / 10.1 |
| Cost per intent, average | $0.00089 | $0.00094 |
| Cost of all, at list price | $0.0356 | $0.0374 |

Cost is tokens times list price. We used the free plans, so nothing was paid. No conversation failed because of a provider; two requests met a rate limit, and the next model took over.

- **Infeasible by data:** 17 requests ask for something that no open restaurant in that city has, such as egg fried rice without egg. Genie passes if it says so.
- **First try and latest try:** the first run showed two faults. An empty search ended in "May I relax the price?" without saying that there is nothing, and Genie could not
  look up a restaurant by name. Both were fixed, and the ten failed requests were run again, plus five others as a check. The failed runs are still in the report.
- **What this does not show:** the latest column mixes two versions of the code, because the free quota did not allow all 40 twice. Only one run was made of most requests, and a
  model does not answer the same way every time. No request in the set that can be ordered costs more than ₹2,000, so the second question for big orders is covered by the tests only.

The report has every request, every failure, and a query for each request that is impossible: [evals/results/real.md](evals/results/real.md).

```powershell
.venv\Scripts\python -m evals.run
```

runs what is not done yet, and stops when today's free quota is used up. The same command goes on later. More:

| Option | Meaning |
|---|---|
| `--limit 3` | at most 3 requests |
| `--practice` | the scripted model, to try the evals without quota. Its results are kept apart |
| `--again 5,6 --note "what was changed"` | run these once more. The old runs stay |
| `--report` | only write the report again |

To start from zero, move `evals/results/real.jsonl` away.

## Deploy

Two Vercel projects from this one repository: the backend (Python, in Singapore) and the web page. The files `vercel.json` and
`frontend/vercel.json` hold their settings. The database is a Neon Postgres.

### Environment variables

**Backend project**

| Name | Required | Example |
|---|---|---|
| `DATABASE_URL` | yes | `postgresql://USER:PASSWORD@ep-name-123456.ap-southeast-1.aws.neon.tech/DATABASE?sslmode=require` |
| `GROQ_API_KEY` | one of these two, better both | `gsk_...` |
| `GEMINI_API_KEY` | see above | the key from Google AI Studio |
| `ALLOWED_ORIGINS` | yes, once the web page has an address | `https://your-web-project.vercel.app` |
| `PROXY_COUNT` | no | leave it out. The default, 1, is right for Vercel |
| `SIMULATOR_SPEED` | no | leave it out for real time |
| `GROQ_MODEL`, `GROQ_SPARE_MODEL`, `GEMINI_MODEL` | no | only to change a model |

Never set `GENIE_FAKE_MODEL` there: the app would refuse to start. `TEST_DATABASE_URL` stays on your computer.

**Web page project**

| Name | Required | Example |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | yes, or the build stops | `https://your-backend-project.vercel.app` |

It is written into the page during the build, so after a change you must deploy again. Everybody can read it: never put a secret there.

### Step by step

**1. The database.** Create a Neon project in **AWS Asia Pacific 1 (Singapore)**. Press **Connect**, switch **Connection pooling** off, and
copy the address. It must not contain `-pooler`.

**2. Fill it, once.** In PowerShell, in the project folder. The first line asks for the address and keeps it out of your command history:

```powershell
$env:DATABASE_URL = [Net.NetworkCredential]::new("", (Read-Host "Paste the address" -AsSecureString)).Password
```

```powershell
.venv\Scripts\python scripts\seed_production.py
```

```powershell
Remove-Item Env:DATABASE_URL
```

It must print `restaurants: 120` and `dishes: 3000`. Running it again changes nothing. The app never does this by itself.

**3. The backend.** Push the repository. In Vercel: **Add New > Project**, choose the repository, leave **Root Directory** as it is, and add the
variables of the backend, still without `ALLOWED_ORIGINS`. Press **Deploy**, and note the address under **Domains**.

**4. The web page.** **Add New > Project** again with the same repository. Set **Root Directory** to `frontend`, add `NEXT_PUBLIC_API_URL` with the
backend's address, and deploy.

**5. Introduce them.** In the backend project, add `ALLOWED_ORIGINS` with the address of the web page, starting with `https://`. Then
**Deployments > ... > Redeploy**. Without this, the page says that it cannot reach the kitchens.

Use the short addresses under **Domains**. The long ones of single deployments ask for a Vercel login, and are not in `ALLOWED_ORIGINS`.

### Test it

In Git Bash, macOS or Linux, with your own address in the first line:

```bash
API=https://your-backend-project.vercel.app
curl -i $API/health
curl $API/health/db
curl -X POST $API/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Mumbai","budget":500}'
```

- Both health checks answer `{"status":"ok"}`. If `/health/db` gives 503, check `DATABASE_URL` and step 2.
- `x-vercel-id` in the first answer must contain `sin1`: that is Singapore.

With the token from the last answer, watch Genie's answer arrive piece by piece (this uses some of the free quota):

```bash
TOKEN=paste-the-token
curl -N -X POST $API/api/chat -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"message":"Something spicy under 400 rupees","conversation_id":"deploy-test-1"}'
```

Then the MCP server, with MCP Inspector:

```bash
npx @modelcontextprotocol/inspector --web --transport http --server-url $API/mcp --header "Authorization: Bearer $TOKEN"
```

Turn on the switch, open **Tools**, and run `search_restaurants`. Last, open the web page and press **Try the demo**.

### Limits

Per hour and IP address: 1,000 test tokens, 20 demo sessions, 60 chat messages. Each running copy of the app counts for itself.

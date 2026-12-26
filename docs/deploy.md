# Deploy

Two Vercel projects from this one repository: the backend (Python, in Singapore) and the web page. The files `vercel.json` and
`frontend/vercel.json` hold their settings. The database is a Neon Postgres.

## Environment variables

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

## Step by step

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

It must print `restaurants: 120`, `dishes: 3000` and `sides: 345`. Running it again changes nothing. The app never does this by itself.

**A database from before 27 December 2026** has no sides yet. Deploy the new code first, and then run these three commands once more: they add only the
sides. The new code works without them. The old code would show them in every search.

**3. The backend.** Push the repository. In Vercel: **Add New > Project**, choose the repository, leave **Root Directory** as it is, and add the
variables of the backend, still without `ALLOWED_ORIGINS`. Press **Deploy**, and note the address under **Domains**.

**4. The web page.** **Add New > Project** again with the same repository. Set **Root Directory** to `frontend`, add `NEXT_PUBLIC_API_URL` with the
backend's address, and deploy.

**5. Introduce them.** In the backend project, add `ALLOWED_ORIGINS` with the address of the web page, starting with `https://`. Then
**Deployments > ... > Redeploy**. Without this, the page says that it cannot reach the kitchens.

Use the short addresses under **Domains**. The long ones of single deployments ask for a Vercel login, and are not in `ALLOWED_ORIGINS`.

## Test it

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

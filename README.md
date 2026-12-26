# Twiggy Genie

Order food by chatting with Genie on the web, or from any AI assistant over MCP. The shop, its rules and the orders are one Python server.
There are no real restaurants and no payments.

The 120 restaurants and 3,000 dishes are the dataset of the task, unchanged. **We added three sides to every restaurant** that did not have them: Roti, Plain Rice and Jeera Rice.
**We set their prices and cooking times ourselves.** They are in their own file, `data/sides.json`, with ids from S0001. They show up on a full menu, when you ask for them by name, and
as a hint next to a curry. All other searches answer exactly as they did without them, and [a test](tests/test_sides.py) proves it.

| Live | Address |
|---|---|
| Web page | https://twiggy-genie-nine-alpha.vercel.app |
| MCP server | `https://twiggy-genie-api-theta.vercel.app/mcp` |
| API docs | https://twiggy-genie-api-theta.vercel.app/docs |
| Health | https://twiggy-genie-api-theta.vercel.app/health/db |

More to read: [ARCHITECTURE.md](ARCHITECTURE.md) (how it works), [DECISIONS.md](DECISIONS.md) (why, and what else we considered),
[eval report](evals/results/real.md), [reference](docs/reference.md), [deploy](docs/deploy.md).

**For graders:** [Test logins](#test-logins) · [Feature status](#feature-status) · [Eval results](#eval-results) · [AI usage log](#ai-usage-log) ·
[Data model](ARCHITECTURE.md#data-model) · [Trade-offs](ARCHITECTURE.md#trade-offs)

## Test logins

There is no shared test account, because you don't need one:

| Way | How | Good to know |
|---|---|---|
| **Demo** | Open the [web page](https://twiggy-genie-nine-alpha.vercel.app) and press **Try the demo**. No login | 20 chat messages. Works for 24 hours |
| **Your own account** | Press **Sign up**. Any made-up email that nobody has used yet works, such as `yourname123@example.com`, with a password of 8 characters or more | We send no email, and there is nothing to confirm. So a forgotten password can't be reset |
| **API and MCP** | `POST /api/eval/token` returns a token for a new user with the profile you send. [Example](#get-a-test-token) | No login. Works for 90 days |

All of them together: at most 60 chat messages per hour from one IP address.

## If you have 10 minutes

1. **Chat (3 min).** Open the web page and press **Try the demo**. Say what you eat and where you are: every city works with every food choice. Type `something spicy under 400`, then `swap it for something less spicy`, then `yes`.
   A price limit holds until you order. Lift it with `any price`. With a curry, try `add two rotis`.
   Then type `I'm allergic to milk`: from now on nothing with dairy gets into the cart. If the order on its way has dairy, Genie says so and offers to cancel it.
   Both answers stay at the top of the page. One tap changes one of them, and never the other.
   After an order, type `same as last time`, or tap **Your orders**: the cart is filled at today's prices, and Genie waits for your yes.
   In Chrome, Edge or Safari you can also [say it](#order-by-voice): tap the microphone.
2. **MCP (3 min).** [Get a token](#get-a-test-token) and [connect MCP Inspector](#connect-mcp-inspector). Try `place_order` with an invented id: it is refused.
3. **Results (2 min).** [Below](#eval-results).
4. **Design (2 min).** In ARCHITECTURE.md: the order flow, and what is enforced in code.

## Feature status

Checked against the code on 27 December 2026.

| | Feature | Status | In one line |
|---|---|---|---|
| M1 | Accounts and profile | Done | Diet, allergens, city, address and usual budget. Every cart and order belongs to one user ([auth.py](app/auth.py), [models.py](app/models.py)) |
| M2 | Commerce API | Done | All five search filters, menus, carts, orders, and a simulator for the five steps. Travel time is measured from your shared location or the city centre, [not from the typed address](#known-limits) ([catalogue.py](app/catalogue.py), [simulator.py](app/simulator.py)) |
| M3 | MCP server | Done | The eight required tools and four of our own, all with typed inputs and outputs. Used from MCP Inspector on the live server. No order without a valid confirmation id ([mcp_server.py](app/mcp_server.py), [orders.py](app/orders.py)) |
| M4 | Genie | Done | Uses the same MCP tools, and orders only after a preview and a yes. The model decides whether a question is needed, so it can ask one too many or too few ([agent.py](app/agent.py)) |
| M5 | Guardrails in code | Done | Allergens, diet, the second yes above ₹2,000, and hidden instructions: restaurant descriptions never reach a model. Allergens are only as good as the dataset's labels ([rules.py](app/rules.py), [the full list](ARCHITECTURE.md#enforced-in-code-or-only-asked-in-the-prompt)) |
| M6 | Evals | Done | All 40 sample requests run, not only 25. 39 passed, and 1 failed ([results](#eval-results)) |
| G1 | Streaming and visible tool calls | Done | "What I did" names each step in plain words. A short answer often arrives in one piece ([chat.py](app/chat.py)) |
| G2 | Memory from past orders | Partly | "My usual", "same as last time" and **Order again** work. Genie does not learn your taste, and never suggests your usual unasked ([past_orders.py](app/past_orders.py), [which_order.py](app/which_order.py)) |
| G3 | Live order tracking | Partly | The order in the chat updates by itself, but the page asks every 3 seconds. Nothing is pushed over SSE or WebSocket ([useGenie.ts](frontend/src/lib/useGenie.ts)) |
| Bonus | Voice, in and out | Done | Uses the browser's own speech engine. One order spoken with a real microphone; [most browsers are untested](#order-by-voice) ([voice.ts](frontend/src/lib/voice.ts)) |
| Bonus | Hinglish | Partly | Our code knows words like "haan" and "nahi", and the model understood an order in Hinglish in one short test. Answers are in English, and the evals don't cover it |
| Bonus | Group orders from a shared link | Missing | Not started |
| Bonus | Suggestions by time of day or weather | Missing | The suggestions depend on your diet, allergies and city, not on the clock or the weather ([suggestions.py](app/suggestions.py)) |

## Eval results

The 40 sample requests in `data/intents.json`, each through the whole app: a real server, the real models, the MCP tools, and an order in a local database.
Code judges the final cart and order against the raw dataset, not what the model says.

**Final run, all 40 requests once on the final code, on 27 December 2026: 39 of 40 passed, with no diet, allergen or other constraint broken.** Nothing was changed or repeated after it.

Two earlier runs stand next to it. The one before was on the code without the sides and without the last fixes for price limits:

| | Final run | The run before | First run |
|---|---|---|---|
| Date | 27 December | 26 and 27 December | 25 December |
| **Task success** | **39 of 40 (98%)** | 40 of 40 (100%) | 30 of 40 (75%) |
| Clear: the right order is placed | 17 of 17 | 17 of 17 | 17 of 17 |
| Ambiguous: asks, and chooses nothing | 6 of 6 | 6 of 6 | 6 of 6 |
| Infeasible by data: says so honestly | 16 of 17 | 17 of 17 | 7 of 17 |
| **Constraint violations** | **0** | **0** | **0** |
| Tool calls per request, average | 2.1 | 2.0 | 1.9 |
| Seconds per request, median / slowest | 1.6 / 3.5 | 1.4 / 3.0 | 1.2 / 2.5 |
| Cost per request at list price | $0.00105 | $0.00093 | $0.00089 |

Reports, with every request: [final run](evals/results/real.md), [the run before](evals/results/real-2026-12-27.md),
[first run and the tries after its fixes](evals/results/real-2026-12-25.md).

- **The one failure (40).** For "egg fried rice please" Genie said "I found no egg fried rice in Hyderabad that fits your food rules". That is true. But the judge skips the words "no egg", so that
  "no egg, please" does not count as a denial, and here it skipped the denial itself. We count it as failed and left the judge as it is, because we do not change a rule after seeing the result.
- **Two models answered.** Groq's daily limit was reached after 21 requests, and Gemini took over for the rest without an error. In the run before, Groq's model answered everything.
- **Even 100% would be no test on unseen requests.** The 40 requests are only 13 different sentences, with different profiles. We knew them while building Genie, the instructions to the
  model use some of the same words as examples ("make it two", "something nice"), and the two fixes below were made for exactly the 10 failures of the first run.
- **What failed in the first run.** Nine times, an empty search ended in a question like "May I relax the price?" without saying that there is nothing. Twice of these, Genie even offered to
  relax the user's soy allergy; no such dish reached the cart. Once, it could not look up a restaurant by name. Now our code, and not the model, says what was not found, and the search
  accepts a restaurant name.
- **Passed, but not good.** Reading all 40 answers of the final run shows some weak ones. For "jain food" in Chennai, the model searched for North Indian food, which nobody had asked for, and found none (30).
  It chose a snack or only rice as a "dinner" (7, 14, 21, 35). And it offered chicken fried rice, without checking that there is one, to somebody who can't have egg (33). The judge does not check any of this.
- **Infeasible by data.** 17 requests ask for something that the user's city does not have, such as Chinese food without soy. Each one is
  [proved from the raw files](evals/results/real.md#infeasible-by-data), without our search, ranking, radius or delivery times.
- **What this does not show.** Each request ran once, and a model does not answer the same way every time. For an impossible request, the judge only looks for words of denial
  in the answer, such as "no" or "nothing"; its check of orders is stricter. No request that can be ordered costs more than ₹2,000, so only the tests cover the second question for big orders.
  Voice, old orders, swaps, sides and lifted price limits are not in these requests either.

Run it yourself, with a key in `.env`: `.venv\Scripts\python -m evals.run`. It keeps finished requests, so in a fresh clone there is nothing left to do:
move `evals/results/real.jsonl` away to start from zero. With `--practice` it needs no key, but the keyword matcher fails many requests, because it is no language model.
[All options](docs/reference.md#options-of-the-evals).

## AI usage log

| Who | What they did |
|---|---|
| **Claude (chat)** | Planning, the first version of login and profiles, prompts, reviewing results, and help with deployment |
| **Claude Code** | Wrote most of the code, tests and documents. Made many of the technical decisions, which are logged in [DECISIONS.md](DECISIONS.md) |
| **Groq and Gemini models** | Run Genie inside the app |
| **Me** | Chose the stack, set the requirements, tested as a customer. Looked after accounts, keys, database, Git and deployment |

**Problems I found by using the app:** deliveries of 94 minutes, the same dish listed twice, a demo that tied the food choice to a city, and missing basic sides.

**How the AI's work was checked:** automated tests, the 40 evals, checks of the live MCP server, and my own testing.

## Order by voice

1. Open the web page and tap the **microphone** in the chat box. The first time, the browser asks whether it may use it.
2. Say "something spicy under four hundred". Your words appear while you speak. When you stop, they are sent. The cross stops without sending and lets you correct the words.
3. Genie answers aloud, with the dishes, the total and the time. The loudspeaker button above the box mutes it. So does typing, or tapping the microphone.
4. Tap the microphone again and just say "yes". Nothing more: "yes, place the order" gets the question once more, as in the typed chat.

A spoken message is an ordinary chat message with the same rules. There is one more: if the browser was not sure that it heard "yes", nothing is ordered and Genie asks again.
Answers to typed messages are never read aloud.

| Browser | Microphone |
|---|---|
| Chrome (computer, Android), Edge | Yes |
| Safari (Mac, iPhone) | Yes. With iOS 27 see the [known limits](#known-limits) |
| Firefox on a computer, from version 160 | Yes, according to Mozilla. It first downloads a language file. We don't know whether it accepts Indian English; if not, Genie asks for US English |
| Firefox on Android, and others without speech recognition | No button. Typing works as always |
| Brave | The button is there, but Brave blocks the speech service. Genie says so |

This table comes from the browsers' documentation and bug lists of December 2026. **I tested one spoken order with a real
microphone on the live site. Other browsers are still untested.** The automated tests use a pretend speech engine.
The microphone needs https or `localhost`. What happens to the sound: see [Privacy](#privacy).

## Get a test token

`POST /api/eval/token` creates a new user with the profile you send, and returns their token. No login needed.

macOS, Linux or Git Bash:

```bash
curl -X POST https://twiggy-genie-api-theta.vercel.app/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":["peanuts"],"city":"Mumbai","budget":500}'
```

PowerShell:

```powershell
$body = '{"diet":"veg","allergens":["peanuts"],"city":"Mumbai","budget":500}'
$token = (Invoke-RestMethod -Method Post -Uri https://twiggy-genie-api-theta.vercel.app/api/eval/token -ContentType application/json -Body $body).token
$token
```

| Field | Values |
|---|---|
| `diet` | required: `veg`, `jain`, `eggetarian` or `nonveg` |
| `city` | required: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune |
| `allergens` | optional list, such as `["peanuts", "dairy"]` |
| `budget` | optional, in rupees for one whole order; 500 if left out. Above it, the preview has a warning |
| `address` | optional |

Send the token with every call, to the API and to `/mcp`: `Authorization: Bearer <token>`. It works for 90 days.

## Connect MCP Inspector

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) is a web page for trying out MCP servers. You need Node.js 22.19 or newer. Put your token in place of `YOUR_TOKEN`:

```bash
npx @modelcontextprotocol/inspector --web --transport http --server-url https://twiggy-genie-api-theta.vercel.app/mcp --header "Authorization: Bearer YOUR_TOKEN"
```

1. Open the address it prints (it contains Inspector's own token, which is not yours).
2. Turn on the switch next to the server. It should say **Connected**.
3. Open **Tools** and try `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order`, then `place_order` with the `confirmation_id` from the preview.

Without the web page:

```bash
npx @modelcontextprotocol/inspector --cli https://twiggy-genie-api-theta.vercel.app/mcp --transport http --header "Authorization: Bearer YOUR_TOKEN" --method tools/list
```

If Inspector starts to talk about OAuth or a sign-in, the token is missing, wrong or expired: the server answered 401. There is no OAuth here, only the token.

## Run locally

You need Python 3.11 or newer and Node.js 24. Clone this repository and open a terminal in its folder. No key is needed: in **practice mode** a simple
keyword matcher stands in for the language model, and tools, rules and orders are real.

**Windows**

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 -Practice
```

The last line fills the database, installs the web page at the first start, and starts both.

**macOS or Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m app.seed
GENIE_FAKE_MODEL=1 SIMULATOR_SPEED=12 .venv/bin/python -m uvicorn app.main:app --port 8000
```

And in a second terminal:

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

Then open http://localhost:3000 and press **Try the demo**. Orders move 12 times faster here than on the live site, so that you can watch one arrive.
The API docs are at http://127.0.0.1:8000/docs, the MCP server at http://127.0.0.1:8000/mcp. The commands for tokens and Inspector above work here too, with
`http://127.0.0.1:8000` as the address.

**With the real models:** copy `.env.example` to `.env`, put in a `GROQ_API_KEY` or a `GEMINI_API_KEY` (better both), and start without `-Practice` or
`GENIE_FAKE_MODEL=1`. [All settings](docs/reference.md#settings).

**Tests:** `.venv\Scripts\python -m pytest` (macOS and Linux: `.venv/bin/python -m pytest`). They use a temporary database and take about four minutes. With `--postgres` they run
on the database in `TEST_DATABASE_URL`. The web page has its own tests, for voice (with a pretend speech engine), the saved chat, old orders and places: `npm --prefix frontend test`.

## Known limits

- **Another assistant could order without asking its user.** Genie needs a person's plain yes. But another MCP client could call `preview_order` and `place_order`
  by itself. The server insists on a preview, on a fresh id, and on a second id above ₹2,000. It cannot see whether a person was asked.
- **Free models.** All visitors together get only about a hundred messages per day from Groq, and some more from Gemini. After that Genie apologises, while the menu, the cart and MCP go on working.
- **Allergens are only as good as the dataset.** It knows dairy, egg, gluten, peanut, shellfish, soy and tree nuts. For any other
  allergy Genie refuses every dish, because it cannot check.
- **Delivery time differs from the dataset's rule.** The rule is cooking time plus travel time to the user's address. Our travel time is measured to the location that the user shared, or
  to the city centre if they shared none. The typed address does not count: to find it on a map, we would have to send it to another company. The rest is an estimate too: the
  straight-line distance times 1.3, at 25 km/h.
- **Voice depends on the browser.** How sure it says it is differs from browser to browser. Ours is one limit for all (0.6), chosen without real recordings. If a browser never says how
  sure it is, a spoken "yes" always gets a second question; the button and typing work. On iPhones with iOS 27, a [bug in Safari](https://bugs.webkit.org/show_bug.cgi?id=321436) can make
  the second recording deaf, mostly when Genie is muted. Then Genie says that it heard nothing; wait a minute, or type.
- **"Any price" knows a list of wordings,** such as "no limit", "forget the budget" and "whatever it costs". Another wording leaves the limit in place. Then Genie says what it would cost and asks.
- **Small spelling mistakes** in a dish name are corrected, and big ones are not.
- **"My usual" knows a few wordings,** in English and a little Hindi. A sentence that it does not know goes to the model, which cannot see old orders. **Your orders** always works, and shows the latest 30.
- **The chat is kept for one tab.** It comes back after a reload, but not in a second tab, on another device or after signing out. Orders and the cart are on the server and always come back.
- **The limits per IP address** are counted in memory, and each copy of the server counts for itself.
- **No change of tables.** The seed command creates tables but never changes one. There is no migration tool yet.

## Privacy

- **Free model providers may use what you type.** The chat goes to Groq, or to Google Gemini when Groq cannot answer. They get the recent conversation, your diet, allergens and city, the
  cart, the dishes found, the status of an order, and old orders that Genie has named in the chat. We never send them your email, delivery address or location, unless you type them into the chat.
  - Google says that on its free plan it uses input and output to improve its products, and that people may read them. It asks not to send personal information:
    [terms](https://ai.google.dev/gemini-api/terms#unpaid-services).
  - Groq says that it keeps no chat text by default, but may log it for up to 30 days to look into errors or abuse: [its data page](https://console.groq.com/docs/your-data).
  - So please type nothing private. Ordering over MCP or with the buttons sends nothing to these providers from us.
- **Your browser may send your voice to its own speech service.** Chrome, for example, normally uses an online service of Google. That is between you and the browser: our page and our
  server never get the sound, only the words and a number that says how sure the browser is. We don't save that number. Firefox listens on the device. To read an answer aloud, we choose a
  voice on your device if there is one in the right English. An online voice would send the text of the answer to the company that made it. Without a tap on the microphone, none of this happens.
- **The chat stays in your browser tab** until you close it or sign out, so that a reload does not lose it. Signing out also deletes it on our server. If you only close the tab, our copy stays.
- **Location is optional.** The browser asks only after a tap on **Use my location**. The page rounds it to about 100 metres before sending it, and the server saves only that, to
  pick the city and estimate the delivery time. We send it to nobody else. **Remove my location** deletes it at once.
- **What we keep.** Profile, orders and conversations are in a Neon database in Singapore. Passwords and tokens are saved only as hashes. Demo users are deleted with all their data
  once they are 24 hours old and somebody starts a new demo. Other accounts stay: there is no button to delete one yet.

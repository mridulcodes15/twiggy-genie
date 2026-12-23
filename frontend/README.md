# Genie web app (prototype)

A clickable prototype with mock data. It calls no backend and no AI model yet.

## Run it

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. "Try the demo" needs no typing. To log in, any email and any password of 8 characters work: you get a veg user in Pune
with a peanut allergy. "Sign up" lets you choose. All three open the same app.

## Things to type

| Type or tap | Shows |
| --- | --- |
| Something spicy under ₹300, no peanuts | Tool steps, dish flies into the cart, order ticket |
| `make it two`, then `yes` | Change by chat, budget and order, tracking |
| Lemon rice, please | Refusal because of peanuts, with a safe dish instead |
| Chole bhature for 10 at the office | Above ₹2,000: a second question before ordering |
| Veg dinner for two | Skeletons, then dishes to add |
| `dosa` while the cart is from another kitchen, then Add | One kitchen at a time |
| `show me an error` | The connection error |
| Use my location | The browser asks. Refuse, and you pick a city by hand |
| `track` / `cancel` | Order status, cancelling |

## Where things are

| File | Job |
| --- | --- |
| `src/lib/useGenie.ts` | All state and actions. Start reading here. |
| `src/lib/script.ts` | Turns a message into a plan. Stands in for the AI model. |
| `src/lib/mockData.ts` | 4 restaurants and 26 dishes copied from `data/`. |
| `src/lib/safety.ts` | Copy of `app/rules.py` for the mock. The server decides later. |
| `src/lib/demo.ts` | The three demo profiles and the message limit. |
| `src/lib/location.ts` | Asks the browser, finds the nearest city. Copy of `app/eta.py` for the mock. |
| `src/lib/types.ts` | Data shapes, following `app/schemas.py`. |
| `src/app/page.tsx` | Puts the screens together. |
| `src/app/globals.css` | Colours, fonts, buttons. |
| `src/components/` | One file per part of the screen, each with its own CSS file. |

To connect it to the real backend, replace `script.ts`, `mockData.ts`, `safety.ts` and `cartMath.ts` with server answers, and keep the components.

Screenshots are in `screenshots/`.

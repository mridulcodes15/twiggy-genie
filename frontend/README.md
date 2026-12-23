# Genie web app

The chat, cart and tracking page. It talks to the backend in `app/`. All decisions about food and money are made there.

## Run it

The easiest way starts the backend too. See the [main README](../README.md#run-the-whole-app). For the page alone:

```powershell
npm install
npm run dev
```

Open http://localhost:3000.

## Settings

Put them in `.env.local`, or in the settings of the host. `.env.example` lists them.

| Name | Meaning | When empty |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | Address of the backend | `http://127.0.0.1:8000`. A production build fails without it |
| `NEXT_PUBLIC_MOCK` | `1`: fixed answers, no backend, for work on the design | off |

For a chat without a language model but with everything else real, use the practice mode of the backend instead.

## Things to type

| Type or tap | Shows |
| --- | --- |
| Something spicy under ₹400 | Tool steps, the cart, the preview |
| `swap it for something less spicy` | A swap at the same restaurant |
| `yes` | The order and its tracking |
| Lemon rice, please (with the peanut allergy) | A refusal with the reason |
| `I'm allergic to milk` | The profile gets stricter at once |
| Paneer for 10 at the office | Above ₹2,000: a second question |

## Where things are

| File | Job |
| --- | --- |
| `src/lib/useGenie.ts` | All state and actions. Start reading here. |
| `src/lib/api.ts` | The list of calls, and the choice between real and mock |
| `src/lib/server.ts` | The real calls, and the reader of the chat stream |
| `src/lib/mock/` | The pretend server for mock mode |
| `src/lib/types.ts` | Data shapes, following `app/schemas.py` and `docs/chat-events.md` |
| `src/lib/labels.ts` | Words for allergens, diets and statuses |
| `src/lib/location.ts`, `demo.ts` | Asking the browser for a location; the three demo cards |
| `src/app/page.tsx` | Puts the screens together |
| `src/components/` | One file per part of the screen, each with its own CSS file |

Screenshots are in `screenshots/` (not in git).

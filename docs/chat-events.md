# The chat endpoint, for the front end

`POST /api/chat` with `Authorization: Bearer <token>` and this JSON:

| Field | Meaning |
|---|---|
| `message` | What the user wrote, 1 to 1000 letters |
| `conversation_id` | Make one with `crypto.randomUUID()` when a chat starts, and keep sending it. A new id is a new chat |
| `confidence` | Only for a spoken message: how sure the browser is about the words, from 0 to 1. Send 0 if it does not say. A "yes" below 0.6 orders and cancels nothing: Genie asks again. Leave it out for typed messages |
| `after_reload` | `true` for the first message after the page was loaded again. A "yes" then orders nothing: Genie shows the preview once more. Leave it out otherwise |

`DELETE /api/chat/{conversation_id}` forgets a conversation, with its open preview. The page calls it at sign-out.

## If the message is refused

The answer is ordinary JSON, `{"detail": "..."}`, with one of these codes. No stream starts and nothing is remembered.

| Code | Why | What to do |
|---|---|---|
| 401 | No token, or it has expired | Go to the login screen |
| 409 | Genie is still busy with the last message | Show `detail`, keep the text in the box |
| 422 | Empty or too long, or a wrong `confidence` | Prevent it in the text box |
| 429 | A message limit | Show `detail` as a normal reply from Genie. Cart, order and tracking keep working |
| 503 | No model key on the server | Show `detail` |

## If it is accepted

The answer is a stream of events (`text/event-stream`). Each has a name and one line of JSON, then an empty line:

```
event: tool_start
data: {"id": 1, "tool": "search_restaurants", "summary": "Checking open places"}

```

The browser's `EventSource` cannot send a POST, so read `response.body` with a reader and split at the empty lines.
A network piece can end in the middle of an event: keep the rest until the next piece arrives.

```ts
type ChatEvent =
  // A piece of Genie's answer. Add it to the current bubble. After any other event, start a new bubble.
  | { event: "text"; data: { text: string } }

  // Forget the text since the last other event: the answer broke off, or it was only what the model said
  // before it used a tool. What comes next replaces it.
  | { event: "text_reset"; data: {} }

  // A tool begins. `summary` is ready to show.
  | { event: "tool_start"; data: { id: number; tool: string; summary: string } }

  // The same `id` is finished. `summary` says what was done, like "Previewed your order". `ok: false` means the shop refused:
  // then `summary` says what was tried, and why it failed.
  | { event: "tool_end"; data: { id: number; tool: string; ok: boolean; summary: string;
                                 details: { input: object; output: object } } }

  // The whole cart. Replace the old one.
  | { event: "cart"; data: Cart }

  // The food rules became stricter, because the user said so in the chat. Update the food choice at the top.
  | { event: "profile"; data: { diet: string; allergens: string[]; unknown_allergens: string[] } }

  // The wish is outside the food choice, or a message tried to loosen the food rules. Show a button that opens the
  // food choice. Only the user's own tap may change it: PATCH /api/me.
  | { event: "food_choice"; data: {} }

  // Old orders to choose from, or as the answer to "what did I have last week?". The button of each one sends
  // the message "Order 7 again".
  | { event: "past_orders"; data: { orders: Order[] } }

  // The cart is not empty, and an old order would replace it. Two buttons, which send the messages
  // "Replace my cart with order 7" and "Keep my cart". Never "yes": it could answer something newer.
  | { event: "replace_cart"; data: { order_id: number } }

  // Show the order card with a yes button. The button sends the message "yes".
  | { event: "preview"; data: Preview }

  // A new order, or the current state of one after tracking or cancelling.
  | { event: "order"; data: Order }

  // Genie could not finish. Offer "try again" if can_retry.
  | { event: "error"; data: { message: string; can_retry: boolean } }

  // Always the last event, also after an error. The numbers are for the evals.
  | { event: "done"; data: { tool_calls: number; input_tokens: number; output_tokens: number } };

type Restaurant = { id: string; name: string; city: string; cuisine: string; rating: number; price_band: number;
                    open_hours: string; is_open: boolean };

type Cart = {
  restaurant: Restaurant | null;       // null when the cart is empty
  items: { dish_id: string; name: string; option: string | null; spice_level: number; unit_price: number; quantity: number;
           line_total: number; veg_type: string; jain_friendly: boolean; allergens: string[]; rating: number;
           problem: string | null }[];   // why this dish must go
  total: number;                       // whole rupees
  eta_minutes: number | null;
  problems: string[];                  // anything here stops the order
};

type Preview = {
  cart: Cart;
  delivery_city: string;
  delivery_address: string;            // from the profile, empty if there is none
  budget_warning: string | null;
  needs_second_confirmation: boolean;  // above ₹2,000
  is_second_question: boolean;         // true: this is the "are you sure?" of a big order
  max_total: number | null;            // the limit the user named
  expires_at: string;                  // 10 minutes after the preview
};

type Order = {
  id: number;
  status: "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
  restaurant_name: string;
  items: { dish_id: string; name: string; unit_price: number; quantity: number }[];
  total: number; delivery_city: string; delivery_address: string;
  placed_at: string; eta_minutes: number; minutes_left: number; can_cancel: boolean;
};
```

## Good to know

- Texts can contain a line break. Show it as one.
- Names of models and error codes never appear in these events. They are only in the server log.
- **A preview is open for one message only.** Any message closes it: a plain yes orders, everything else does not. Grey out
  the yes button of older cards.
- A plain yes is `yes`, `yep`, `yeah`, `haan`, `go ahead`, `place it` or `place the order`, with `please` if you like.
- Nearly a yes, such as `ok`, `haan ji`, `yess` or 👍, orders nothing. Genie says so and shows a fresh preview, without a model and for free.
- If the wanted dish exists but is not allowed, `details.output.refused_dish` of `search_restaurants` holds it, with its `reason`.
- A yes or no to an open question, and a no to a preview, are answered without a model too, and are free.
- "My usual", "same as last time" and "what I had on Friday" need no model either, and are free.
- "Check my order" shows a fresh preview without a model. It does not count as a demo message.
- When the user taps Add or + on the web page, call the REST routes under `/api/cart`. Genie sees the new cart with the
  next message, and an open preview then needs a new yes.
- If the connection breaks, the turn still finishes on the server. Load the cart again with `GET /api/cart`.
- Every name and text in these events is data. Show it as text, never as HTML.

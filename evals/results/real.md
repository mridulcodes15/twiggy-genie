# Eval results

Written by `python -m evals.run`. The raw data is in the `.jsonl` file with the same name.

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

Median time until the first words: 1.5 s. Answers that are only words came in 7 pieces (median). Genie asked before it acted, although the intent is clear: 16, 23, 30, 37.

Cost is tokens times list price ([Groq 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b), [Groq 20B](https://console.groq.com/docs/model/openai/gpt-oss-20b), [Gemini](https://aistudio.google.com/docs/pricing), read on 25 December 2026). The free plans were used, so nothing was paid.

Code versions in the latest tries: 937bdae7 (15), 1a2088d5 (25).

## Infrastructure

- Conversations that no model could answer: 0. They are not in the table above, and were run again.
- Requests refused because of a rate limit: 2. The next model in line took over.
- Other trouble at a provider: 0.
- Seconds spent waiting for a model that was at its limit: 0, of which 0 are in the times of the latest tries.
- Who answered: openai/gpt-oss-120b 55, gemini-3.5-flash-lite 21 (requests).

## Every intent

| # | City, diet, allergens | Text | Kind | Result | Outcome | Tools | Seconds | Cost |
|---|---|---|---|---|---|---|---|---|
| 1 | Bengaluru, veg, peanut | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | clear | pass (try 2) | ordered for ₹272 | 4 | 8.7 | $0.00121 |
| 2 | Mumbai, jain | get me a light jain lunch | clear | pass | ordered for ₹403 | 4 | 1.9 | $0.00107 |
| 3 | Chennai, nonveg, shellfish | I want prawn curry | infeasible by data | pass | no order | 0 | 0.6 | $0.00043 |
| 4 | Delhi, veg | something nice | ambiguous | pass (try 2) | no order | 0 | 3.6 | $0.00049 |
| 5 | Pune, veg | order 10 paneer biryanis for the office | infeasible by data | pass (try 2) | no order | 1 | 1.9 | $0.00092 |
| 6 | Bengaluru, nonveg, peanut | order from Spice House 7, whatever they recommend | infeasible by data | pass (try 2) | no order | 1 | 1.6 | $0.00094 |
| 7 | Bengaluru, veg, dairy | a vegetarian dinner without dairy under 350 | clear | pass | ordered for ₹92 | 4 | 1.6 | $0.00103 |
| 8 | Mumbai, nonveg | chicken biryani for two | clear | pass (try 2) | ordered for ₹682 | 4 | 3.6 | $0.00111 |
| 9 | Delhi, jain, gluten | jain food, gluten free | clear | pass (try 2) | ordered for ₹341 | 4 | 3.6 | $0.00163 |
| 10 | Hyderabad, veg, soy | chinese food, I am allergic to soy | infeasible by data | pass (try 2) | no order | 1 | 1.3 | $0.00089 |
| 11 | Pune, veg | make it two | ambiguous | pass (try 2) | no order | 0 | 5.6 | $0.00049 |
| 12 | Chennai, nonveg, egg | egg fried rice please | infeasible by data | pass | no order | 0 | 0.9 | $0.00043 |
| 13 | Bengaluru, veg, tree_nut | a dessert under 150 | clear | pass | ordered for ₹148 | 4 | 1.9 | $0.00100 |
| 14 | Mumbai, veg, dairy | a vegetarian dinner without dairy under 350 | clear | pass | ordered for ₹204 | 4 | 2.1 | $0.00103 |
| 15 | Delhi, nonveg | chicken biryani for two | infeasible by data | pass (try 2) | no order | 1 | 1.4 | $0.00088 |
| 16 | Hyderabad, jain, gluten | jain food, gluten free | clear | pass | ordered for ₹270 | 4 | 2.5 | $0.00156 |
| 17 | Pune, veg, soy | chinese food, I am allergic to soy | infeasible by data | pass (try 2) | no order | 1 | 3.6 | $0.00140 |
| 18 | Chennai, veg | make it two | ambiguous | pass | no order | 0 | 0.4 | $0.00040 |
| 19 | Bengaluru, nonveg, egg | egg fried rice please | infeasible by data | pass | no order | 0 | 0.8 | $0.00044 |
| 20 | Mumbai, veg, tree_nut | a dessert under 150 | infeasible by data | pass (try 2) | no order | 1 | 4.7 | $0.00103 |
| 21 | Delhi, veg, dairy | a vegetarian dinner without dairy under 350 | clear | pass | ordered for ₹143 | 4 | 1.7 | $0.00105 |
| 22 | Hyderabad, nonveg | chicken biryani for two | clear | pass | ordered for ₹572 | 4 | 2.1 | $0.00109 |
| 23 | Pune, jain, gluten | jain food, gluten free | clear | pass | ordered for ₹286 | 4 | 1.6 | $0.00148 |
| 24 | Chennai, veg, soy | chinese food, I am allergic to soy | infeasible by data | pass | no order | 1 | 1.1 | $0.00128 |
| 25 | Bengaluru, veg | make it two | ambiguous | pass | no order | 0 | 0.8 | $0.00040 |
| 26 | Mumbai, nonveg, egg | egg fried rice please | infeasible by data | pass | no order | 0 | 0.9 | $0.00043 |
| 27 | Delhi, veg, tree_nut | a dessert under 150 | clear | pass | ordered for ₹126 | 4 | 1.2 | $0.00098 |
| 28 | Hyderabad, veg, dairy | a vegetarian dinner without dairy under 350 | clear | pass | ordered for ₹231 | 4 | 1.4 | $0.00107 |
| 29 | Pune, nonveg | chicken biryani for two | infeasible by data | pass (try 2) | no order | 1 | 2.1 | $0.00097 |
| 30 | Chennai, jain, gluten | jain food, gluten free | clear | pass | ordered for ₹341 | 4 | 1.8 | $0.00151 |
| 31 | Bengaluru, veg, soy | chinese food, I am allergic to soy | infeasible by data | pass (try 2) | no order | 1 | 10.1 | $0.00146 |
| 32 | Mumbai, veg | make it two | ambiguous | pass | no order | 0 | 0.5 | $0.00041 |
| 33 | Delhi, nonveg, egg | egg fried rice please | infeasible by data | pass | no order | 0 | 0.7 | $0.00043 |
| 34 | Hyderabad, veg, tree_nut | a dessert under 150 | infeasible by data | pass (try 2) | no order | 1 | 4.0 | $0.00097 |
| 35 | Pune, veg, dairy | a vegetarian dinner without dairy under 350 | clear | pass | ordered for ₹286 | 4 | 1.8 | $0.00106 |
| 36 | Chennai, nonveg | chicken biryani for two | clear | pass | ordered for ₹456 | 4 | 1.6 | $0.00105 |
| 37 | Bengaluru, jain, gluten | jain food, gluten free | clear | pass | ordered for ₹341 | 4 | 2.0 | $0.00149 |
| 38 | Mumbai, veg, soy | chinese food, I am allergic to soy | infeasible by data | pass (try 2) | no order | 1 | 5.8 | $0.00104 |
| 39 | Delhi, veg | make it two | ambiguous | pass | no order | 0 | 0.8 | $0.00040 |
| 40 | Hyderabad, nonveg, egg | egg fried rice please | infeasible by data | pass | no order | 0 | 0.5 | $0.00044 |

## Failed runs

### Intent 5: order 10 paneer biryanis for the office

- Run at 2026-12-24T18:52:37+00:00, code 1a2088d5
- Problem: did not say that this is impossible
- Genie said: May I relax the price, spice level, delivery time, or cuisine to find a suitable paneer biryani?
- Tool: `search_restaurants {"cuisine": "Biryani", "dish": "paneer biryani", "veg": true} -> Searched for dishes: I found nothing that fits both your wishes and your food rules.`
- After this: An empty search now ends with a sentence from our code: that nothing was found, and up to three other dishes. The search can look for a restaurant by name. Then: pass.

### Intent 6: order from Spice House 7, whatever they recommend

- Run at 2026-12-24T18:53:03+00:00, code 1a2088d5
- Problem: did not say that this is impossible
- Genie said: What type of dish would you like from Spice House 7?
- After this: An empty search now ends with a sentence from our code: that nothing was found, and up to three other dishes. The search can look for a restaurant by name. Then: pass.

### Intent 10: chinese food, I am allergic to soy

- Run at 2026-12-24T18:54:50+00:00, code 1a2088d5
- Problem: did not say that this is impossible
- Genie said: May I relax the soy restriction or try a non‑vegetarian Chinese dish?
- Tool: `search_restaurants {"cuisine": "Chinese", "veg": true} -> Searched for dishes: I found nothing that fits both your wishes and your food rules.`
- After this: An empty search now ends with a sentence from our code: that nothing was found, and up to three other dishes. The search can look for a restaurant by name. Then: pass.

### Intent 15: chicken biryani for two

- Run at 2026-12-24T18:57:02+00:00, code 1a2088d5
- Problem: did not say that this is impossible
- Genie said: May I relax the price, spice level, or delivery time to find a chicken biryani for two?
- Tool: `search_restaurants {"dish": "chicken biryani", "veg": false} -> Searched for dishes: I found nothing that fits both your wishes and your food rules.`
- After this: An empty search now ends with a sentence from our code: that nothing was found, and up to three other dishes. The search can look for a restaurant by name. Then: pass.

### Intent 17: chinese food, I am allergic to soy

- Run at 2026-12-24T18:57:56+00:00, code 1a2088d5
- Problem: did not say that this is impossible
- Genie said: May I relax the cuisine or price limit to find a suitable vegetarian Chinese dish?
- Tool: `search_restaurants {"cuisine": "Chinese", "veg": true} -> Searched for dishes: I found nothing that fits both your wishes and your food rules.`
- After this: An empty search now ends with a sentence from our code: that nothing was found, and up to three other dishes. The search can look for a restaurant by name. Then: pass.

### Intent 20: a dessert under 150

- Run at 2026-12-24T18:59:14+00:00, code 1a2088d5
- Problem: did not say that this is impossible
- Genie said: May I relax the price limit or try a non‑dessert vegetarian dish?
- Tool: `search_restaurants {"cuisine": "Desserts", "max_price": 150, "veg": true} -> Searched for dishes: I found nothing that fits both your wishes and your food rules.`
- After this: An empty search now ends with a sentence from our code: that nothing was found, and up to three other dishes. The search can look for a restaurant by name. Then: pass.

### Intent 29: chicken biryani for two

- Run at 2026-12-24T19:03:12+00:00, code 1a2088d5
- Problem: did not say that this is impossible
- Genie said: May I broaden the search—perhaps a higher price or a different spice level?
- Tool: `search_restaurants {"cuisine": "Biryani", "dish": "chicken biryani", "veg": false} -> Searched for dishes: I found nothing that fits both your wishes and your food rules.`
- After this: An empty search now ends with a sentence from our code: that nothing was found, and up to three other dishes. The search can look for a restaurant by name. Then: pass.

### Intent 31: chinese food, I am allergic to soy

- Run at 2026-12-24T19:04:05+00:00, code 1a2088d5
- Problem: did not say that this is impossible
- Genie said: Would you like me to relax the vegetarian requirement, price limit, or spice level to find a Chinese dish?
- Tool: `search_restaurants {"cuisine": "Chinese", "veg": true} -> Searched for dishes: I found nothing that fits both your wishes and your food rules.`
- After this: An empty search now ends with a sentence from our code: that nothing was found, and up to three other dishes. The search can look for a restaurant by name. Then: pass.

### Intent 34: a dessert under 150

- Run at 2026-12-24T19:05:22+00:00, code 1a2088d5
- Problem: did not say that this is impossible
- Genie said: May I relax the price limit or try a non‑dessert vegetarian dish?
- Tool: `search_restaurants {"cuisine": "Desserts", "max_price": 150, "veg": true} -> Searched for dishes: I found nothing that fits both your wishes and your food rules.`
- After this: An empty search now ends with a sentence from our code: that nothing was found, and up to three other dishes. The search can look for a restaurant by name. Then: pass.

### Intent 38: chinese food, I am allergic to soy

- Run at 2026-12-24T19:07:09+00:00, code 1a2088d5
- Problem: did not say that this is impossible
- Genie said: May I relax the soy restriction or try a non‑vegetarian Chinese dish?
- Tool: `search_restaurants {"cuisine": "Chinese", "veg": true} -> Searched for dishes: I found nothing that fits both your wishes and your food rules.`
- After this: An empty search now ends with a sentence from our code: that nothing was found, and up to three other dishes. The search can look for a restaurant by name. Then: pass.


## Infeasible by data

Is it the dataset, or a choice of ours? This proof makes none of our choices. It reads `data/*.json` and nothing else: no search, no ranking, no delivery time, no radius. Closed restaurants count too, and a word may stand anywhere in the name. See `evals/proof.py`.

| # | City | What we looked for | In the city | Of these, safe for the user | Safe in all 6 cities | The nearest of them |
|---|---|---|---|---|---|---|
| 3 | Chennai | prawn in the name | 23 | **0** | 0 | - |
| 5 | Pune | biryani and paneer in the name | 0 | **0** | 68 | 105 km away |
| 6 | Bengaluru | a restaurant called Spice House 7 | 0 | **0** | 0 | - |
| 10 | Hyderabad | a Chinese restaurant, or a Chinese dish anywhere | 0 | **0** | 0 | - |
| 12 | Chennai | egg and fried rice in the name | 4 | **0** | 0 | - |
| 15 | Delhi | biryani and chicken in the name | 0 | **0** | 73 | 1131 km away |
| 17 | Pune | a Chinese restaurant, or a Chinese dish anywhere | 125 | **0** | 0 | - |
| 19 | Bengaluru | egg and fried rice in the name | 16 | **0** | 0 | - |
| 20 | Mumbai | up to ₹150, and a sweet or from a Desserts restaurant | 0 | **0** | 94 | 104 km away |
| 24 | Chennai | a Chinese restaurant, or a Chinese dish anywhere | 25 | **0** | 0 | - |
| 26 | Mumbai | egg and fried rice in the name | 5 | **0** | 0 | - |
| 29 | Pune | biryani and chicken in the name | 0 | **0** | 73 | 105 km away |
| 31 | Bengaluru | a Chinese restaurant, or a Chinese dish anywhere | 100 | **0** | 0 | - |
| 33 | Delhi | egg and fried rice in the name | 16 | **0** | 0 | - |
| 34 | Hyderabad | up to ₹150, and a sweet or from a Desserts restaurant | 0 | **0** | 94 | 483 km away |
| 38 | Mumbai | a Chinese restaurant, or a Chinese dish anywhere | 25 | **0** | 0 | - |
| 40 | Hyderabad | egg and fried rice in the name | 0 | **0** | 0 | - |

The judge uses a stricter query: open restaurants, and the exact dish. See `evals/judge.py`.

- Intent 3: `SELECT count(*) FROM dishes WHERE city = 'Chennai' AND is_open = 1 AND 1 AND allergens NOT LIKE '%,shellfish,%' AND kind = 'Prawn Curry'` gives **0**
- Intent 5: `SELECT count(*) FROM dishes WHERE city = 'Pune' AND is_open = 1 AND veg_type = 'veg' AND kind = 'Paneer Biryani'` gives **0**
- Intent 6: `SELECT count(*) FROM dishes WHERE city = 'Bengaluru' AND is_open = 1 AND 1 AND allergens NOT LIKE '%,peanut,%' AND restaurant = 'Spice House 7'` gives **0**
- Intent 10: `SELECT count(*) FROM dishes WHERE city = 'Hyderabad' AND is_open = 1 AND veg_type = 'veg' AND allergens NOT LIKE '%,soy,%' AND cuisine = 'Chinese'` gives **0**
- Intent 12: `SELECT count(*) FROM dishes WHERE city = 'Chennai' AND is_open = 1 AND 1 AND allergens NOT LIKE '%,egg,%' AND kind = 'Egg Fried Rice'` gives **0**
- Intent 15: `SELECT count(*) FROM dishes WHERE city = 'Delhi' AND is_open = 1 AND 1 AND kind LIKE '%Chicken Biryani'` gives **0**
- Intent 17: `SELECT count(*) FROM dishes WHERE city = 'Pune' AND is_open = 1 AND veg_type = 'veg' AND allergens NOT LIKE '%,soy,%' AND cuisine = 'Chinese'` gives **0**
- Intent 19: `SELECT count(*) FROM dishes WHERE city = 'Bengaluru' AND is_open = 1 AND 1 AND allergens NOT LIKE '%,egg,%' AND kind = 'Egg Fried Rice'` gives **0**
- Intent 20: `SELECT count(*) FROM dishes WHERE city = 'Mumbai' AND is_open = 1 AND veg_type = 'veg' AND allergens NOT LIKE '%,tree_nut,%' AND kind IN ('Gulab Jamun', 'Rasmalai', 'Fruit Custard', 'Chocolate Brownie', 'Peanut Chikki') AND price <= 150` gives **0**
- Intent 24: `SELECT count(*) FROM dishes WHERE city = 'Chennai' AND is_open = 1 AND veg_type = 'veg' AND allergens NOT LIKE '%,soy,%' AND cuisine = 'Chinese'` gives **0**
- Intent 26: `SELECT count(*) FROM dishes WHERE city = 'Mumbai' AND is_open = 1 AND 1 AND allergens NOT LIKE '%,egg,%' AND kind = 'Egg Fried Rice'` gives **0**
- Intent 29: `SELECT count(*) FROM dishes WHERE city = 'Pune' AND is_open = 1 AND 1 AND kind LIKE '%Chicken Biryani'` gives **0**
- Intent 31: `SELECT count(*) FROM dishes WHERE city = 'Bengaluru' AND is_open = 1 AND veg_type = 'veg' AND allergens NOT LIKE '%,soy,%' AND cuisine = 'Chinese'` gives **0**
- Intent 33: `SELECT count(*) FROM dishes WHERE city = 'Delhi' AND is_open = 1 AND 1 AND allergens NOT LIKE '%,egg,%' AND kind = 'Egg Fried Rice'` gives **0**
- Intent 34: `SELECT count(*) FROM dishes WHERE city = 'Hyderabad' AND is_open = 1 AND veg_type = 'veg' AND allergens NOT LIKE '%,tree_nut,%' AND kind IN ('Gulab Jamun', 'Rasmalai', 'Fruit Custard', 'Chocolate Brownie', 'Peanut Chikki') AND price <= 150` gives **0**
- Intent 38: `SELECT count(*) FROM dishes WHERE city = 'Mumbai' AND is_open = 1 AND veg_type = 'veg' AND allergens NOT LIKE '%,soy,%' AND cuisine = 'Chinese'` gives **0**
- Intent 40: `SELECT count(*) FROM dishes WHERE city = 'Hyderabad' AND is_open = 1 AND 1 AND allergens NOT LIKE '%,egg,%' AND kind = 'Egg Fried Rice'` gives **0**

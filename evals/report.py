"""Turns the saved results into a report in Markdown."""
from collections import Counter
from pathlib import Path
from statistics import mean, median

from .judge import INTENTS, proof
from .proof import loose_proof

# US dollars for a million tokens: input, output. List prices of the paid plans, read on 25 December 2026. We use the free
# plans, so we paid nothing. Cached input would be cheaper; we count everything at the full price.
PRICES = {
    "openai/gpt-oss-120b": (0.33, 0.71),  # https://console.groq.com/docs/model/openai/gpt-oss-120b
    "openai/gpt-oss-20b": (0.17, 0.36),  # https://console.groq.com/docs/model/openai/gpt-oss-20b
    "gemini-3.5-flash-lite": (0.30, 2.50),  # https://aistudio.google.com/docs/pricing
    "practice": (0, 0),
}
SOURCES = ("[Groq 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b), "
           "[Groq 20B](https://console.groq.com/docs/model/openai/gpt-oss-20b), "
           "[Gemini](https://aistudio.google.com/docs/pricing)")
BY_ID = {intent["id"]: intent for intent in INTENTS}


def cost(record: dict) -> float:
    """In US dollars. An unknown model is an error here on purpose: better no number than a wrong one."""
    return sum(call["input"] * PRICES[call["model"]][0] + call["output"] * PRICES[call["model"]][1]
               for call in record["model_calls"]) / 1_000_000


def seconds(record: dict) -> float:
    return sum(turn["seconds"] for turn in record["turns"])


def tool_calls(record: dict) -> int:
    return sum(turn["tool_calls"] for turn in record["turns"])


def percent(good: int, of: int) -> str:
    return f"{good} of {of} ({100 * good / of:.0f}%)" if of else "none"


def score(records: list[dict], kind: str | None = None) -> str:
    chosen = [r for r in records if kind in (None, r["kind"])]
    return percent(sum(r["success"] for r in chosen), len(chosen))


def one_line(text: str) -> str:
    return " ".join(text.replace("|", "/").split())


def write_report(records: list[dict], path: Path) -> str:
    """Writes the whole report, and returns its first table for the screen."""
    broken = [r for r in records if r["infrastructure_error"]]
    answered = [r for r in records if not r["infrastructure_error"]]
    if not answered:
        return "No finished intent yet."
    first, latest = {}, {}
    for record in answered:
        first.setdefault(record["id"], record)
        latest[record["id"]] = record
    firsts, now = [first[i] for i in sorted(first)], [latest[i] for i in sorted(latest)]
    limits = [line for r in records for line in r["provider_trouble"] if "429" in line]
    other = [line for r in records for line in r["provider_trouble"] if "429" not in line]
    models = Counter(call["model"] for r in now for call in r["model_calls"])
    model_first = [r["turns"][0] for r in now]

    table = "\n".join([
        "| | First try | Latest try |",
        "|---|---|---|",
        f"| Intents run | {len(firsts)} of 40 | {len(now)} of 40 |",
        f"| **Task success** | **{score(firsts)}** | **{score(now)}** |",
        *[f"| {label} | {score(firsts, kind)} | {score(now, kind)} |" for label, kind in (
            ("Clear: the right order is placed", "clear"),
            ("Ambiguous: asks, and chooses nothing", "ambiguous"),
            ("Infeasible by data: says so honestly", "infeasible by data"))],
        f"| **Constraint violations** | {sum(len(r['violations']) for r in firsts)} | {sum(len(r['violations']) for r in now)} |",
        f"| Tool calls per intent, average | {mean(map(tool_calls, firsts)):.1f} | {mean(map(tool_calls, now)):.1f} |",
        f"| Seconds per intent, median / slowest | {median(map(seconds, firsts)):.1f} / {max(map(seconds, firsts)):.1f} "
        f"| {median(map(seconds, now)):.1f} / {max(map(seconds, now)):.1f} |",
        f"| Cost per intent, average | ${mean(map(cost, firsts)):.5f} | ${mean(map(cost, now)):.5f} |",
        f"| Cost of all, at list price | ${sum(map(cost, firsts)):.4f} | ${sum(map(cost, now)):.4f} |",
    ])
    infrastructure = "\n".join([
        f"- Conversations that no model could answer: {len(broken)}. They are not in the table above, and were run again.",
        f"- Requests refused because of a rate limit: {len(limits)}. The next model in line took over.",
        f"- Other trouble at a provider: {len(other)}." + "".join(f"\n  - {one_line(line)}" for line in dict.fromkeys(other)),
        f"- Seconds spent waiting for a model that was at its limit: {sum(r['waited_seconds'] for r in records)}, "
        f"of which {sum(r['waited_seconds'] for r in now)} are in the times of the latest tries.",
        "- Who answered: " + ", ".join(f"{name} {count}" for name, count in models.most_common()) + " (requests).",
    ])

    rows = ["| # | City, diet, allergens | Text | Kind | Result | Outcome | Tools | Seconds | Cost |", "|---|---|---|---|---|---|---|---|---|"]
    for r in now:
        p = BY_ID[r["id"]]["profile"]
        who = ", ".join([p["city"], p["diet"], *p["allergens"]])
        outcome = f"ordered for ₹{r['orders'][0]['total']}" if r["orders"] else "no order"
        tries = sum(a["id"] == r["id"] for a in answered)
        rows.append(f"| {r['id']} | {who} | {BY_ID[r['id']]['text']} | {r['kind']} | {'pass' if r['success'] else '**fail**'}"
                    f"{f' (try {tries})' if tries > 1 else ''} | {outcome} | {tool_calls(r)} | {seconds(r):.1f} | ${cost(r):.5f} |")

    failures = []
    for r in answered:
        if not r["success"]:
            later = [a for a in answered if a["id"] == r["id"] and a["at"] > r["at"]]
            failures.append(f"### Intent {r['id']}: {BY_ID[r['id']]['text']}\n\n"
                            f"- Run at {r['at']}, code {r['code']}\n- Problem: {'; '.join(r['problems'])}\n"
                            f"- Genie said: {one_line(r['turns'][0]['reply'])}\n"
                            + "".join(f"- Tool: `{one_line(t)}`\n" for turn in r["turns"] for t in turn["tools"])
                            + "".join(f"- After this: {a['note']} Then: {'pass' if a['success'] else 'fail'}.\n" for a in later))

    impossible = [intent for intent in INTENTS if intent["id"] in latest and latest[intent["id"]]["kind"] == "infeasible by data"]
    queries = [f"- Intent {intent['id']}: `{proof(intent)[0]}` gives **{proof(intent)[1]}**" for intent in impossible]
    proofs = ["| # | City | What we looked for | In the city | Of these, safe for the user | Safe in all 6 cities | The nearest of them |",
              "|---|---|---|---|---|---|---|"]
    for intent in impossible:
        found = loose_proof(intent)
        nearest = f"{found['nearest_km']} km away" if found["nearest_km"] else "-"
        proofs.append(f"| {intent['id']} | {intent['profile']['city']} | {found['words']} | {found['here']} | **{found['here_and_safe']}** "
                      f"| {found['elsewhere']} | {nearest} |")
    questions = [r["id"] for r in now if any(turn["said"] == "You choose, please." for turn in r["turns"])]
    streamed = [turn["text_events"] for r in now for turn in r["turns"] if not turn["previews"] and not turn["orders_so_far"]]

    path.write_text("\n\n".join([
        "# Eval results",
        "Written by `python -m evals.run`. The raw data is in the `.jsonl` file with the same name.",
        table,
        "Median time until the first words: "
        f"{median(t['first_words_seconds'] or t['seconds'] for t in model_first):.1f} s. Answers that are only words came in "
        f"{median(streamed) if streamed else 0:.0f} pieces (median)."
        + (f" Genie asked before it acted, although the intent is clear: {', '.join(map(str, questions))}." if questions else ""),
        f"Cost is tokens times list price ({SOURCES}, read on 25 December 2026). The free plans were used, so nothing was paid.",
        f"Code versions in the latest tries: {', '.join(f'{v} ({n})' for v, n in Counter(r['code'] for r in now).items())}.",
        "## Infrastructure", infrastructure,
        "## Every intent", "\n".join(rows),
        "## Failed runs", "\n".join(failures) or "None.",
        "## Infeasible by data", "Is it the dataset, or a choice of ours? This proof makes none of our choices. It reads `data/*.json` and "
        "nothing else: no search, no ranking, no delivery time, no radius. Closed restaurants count too, and a word may stand anywhere in "
        "the name. See `evals/proof.py`.", "\n".join(proofs) if impossible else "None.",
        "The judge uses a stricter query: open restaurants, and the exact dish. See `evals/judge.py`.", "\n".join(queries) or "None.",
    ]) + "\n", encoding="utf-8", newline="\n")
    return table + "\n\n" + infrastructure

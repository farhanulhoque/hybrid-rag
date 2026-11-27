"""Human review of a (synthetic) eval set.

The review is what turns "an LLM wrote some questions" into a measurement instrument
you can defend: you inspect a random sample, accept or reject each item against explicit
criteria, and report the acceptance rate with a confidence interval. Rejected items are
excluded from evaluation; `reviewed_only: true` in an experiment restricts scoring to
items a human accepted.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from rich.console import Console
from rich.panel import Panel

from hybridrag.eval.dataset import read_rows, write_rows

CRITERIA = """Accept only if ALL hold:
  1. The question is clear and self-contained (makes sense without seeing the passage).
  2. The evidence really answers it, and the gold answer is correct.
  3. It is a question a real user could plausibly ask (not trivia about wording).
  4. It is specific enough that this passage is THE answer, not one of many."""


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion (well-behaved for small n, unlike p +/- z*se)."""
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def review_stats(rows: list[dict]) -> dict:
    status = [r.get("meta", {}).get("status", "accepted") for r in rows]
    acc, rej = status.count("accepted"), status.count("rejected")
    reviewed = acc + rej
    lo, hi = wilson_interval(acc, reviewed)
    return {
        "total": len(rows), "accepted": acc, "rejected": rej, "unreviewed": status.count("unreviewed"),
        "acceptance_rate": (acc / reviewed) if reviewed else None,
        "acceptance_95ci": [round(lo, 3), round(hi, 3)] if reviewed else None,
    }


def review(path: str | Path, n: int, seed: int, console: Console) -> dict:
    rows = read_rows(path)
    todo = [i for i, r in enumerate(rows) if r.get("meta", {}).get("status") == "unreviewed"]
    random.Random(seed).shuffle(todo)
    todo = todo[:n]
    console.print(Panel(CRITERIA, title="Review criteria"))
    for pos, i in enumerate(todo, start=1):
        r = rows[i]
        meta = r.setdefault("meta", {})
        console.rule(f"{pos}/{len(todo)}  {r['id']}")
        console.print(f"[bold]Q:[/bold] {r['question']}")
        if meta.get("question_original"):
            console.print(f"[dim]original wording: {meta['question_original']}[/dim]")
        console.print(f"[bold]Gold answer:[/bold] {r.get('gold_answer', '-')}")
        console.print(f"[bold]Evidence[/bold] ({meta.get('source_chunk', '?')}): {meta.get('evidence', '-')}")
        while True:
            choice = console.input("[a]ccept  [r]eject  [e]dit question  [s]kip  [q]uit > ").strip().lower()
            if choice == "e":
                new_q = console.input("new question > ").strip()
                if new_q:
                    meta.setdefault("question_original", r["question"])
                    r["question"] = new_q
                    meta["edited"] = True
                continue
            if choice in ("a", "r", "s", "q"):
                break
        if choice == "q":
            break
        if choice == "a":
            meta["status"] = "accepted"
        elif choice == "r":
            meta["status"] = "rejected"
            meta["reject_reason"] = console.input("reason (optional) > ").strip()
        write_rows(path, rows)  # save after every decision; safe to quit any time
    return review_stats(rows)

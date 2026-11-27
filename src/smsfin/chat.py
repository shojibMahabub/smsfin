from __future__ import annotations
from collections import defaultdict
from datetime import date
from .categorize import categorize
from .render import tk

SPEND = ("purchase", "payment", "withdrawal", "fee")
_BUSY = "Sorry, the analyst is unavailable right now. Try again in a minute."


def build_context(conn, today: date, months: int = 12) -> str:
    """Compact, precomputed facts for the LLM (it never sees raw SMS)."""
    y, m = today.year, today.month - (months - 1)
    while m < 1:
        y, m = y - 1, m + 12
    start = f"{y:04d}-{m:02d}-01"
    spent, cats, recv, merchants = defaultdict(int), defaultdict(lambda: defaultdict(int)), defaultdict(int), defaultdict(int)
    for ts, amt, kind, merchant in conn.execute("select ts, amount_paisa, kind, merchant from txn where ts >= ?", (start,)):
        mon = ts[:7]
        if kind == "credit":
            recv[mon] += amt
        elif kind in SPEND:
            cat = categorize(conn, merchant, None, ts, amt)
            if cat != "Transfers":
                spent[mon] += amt
                cats[mon][cat] += amt
                merchants[merchant] += amt
    lines = []
    for mon in sorted(set(spent) | set(recv)):
        top = sorted(cats[mon].items(), key=lambda kv: -kv[1])[:6]
        lines.append(f"{mon} spent={tk(spent[mon])} received={tk(recv[mon])}"
                     + (" | " + ", ".join(f"{c}: {tk(v)}" for c, v in top) if top else ""))
    lines.append("Top merchants (last %d months): " % months
                 + "; ".join(f"{k} {tk(v)}" for k, v in sorted(merchants.items(), key=lambda kv: -kv[1])[:8]))
    dues = conn.execute("select account, due_date, amount_paisa, min_paisa from due where due_date >= ? order by due_date",
                        (today.isoformat(),)).fetchall()
    lines.append("Open dues: " + ("; ".join(
        f"{a} {d}" + (f" {tk(amt)}" if amt is not None else "") + (f" (min {tk(mn)})" if mn is not None else "")
        for a, d, amt, mn in dues) or "none"))
    return "\n".join(lines)


def answer(conn, question: str, today: date, ask) -> str:
    prompt = ("You are a personal finance analyst. Answer ONLY from the data below, in Bangladeshi Taka, "
              "under 120 words, plain text. If the data does not contain the answer, say so.\n\n"
              f"Today: {today.isoformat()}\n{build_context(conn, today)}\n\nQuestion: {question.strip()[:500]}")
    try:
        return ask(prompt).strip() or _BUSY
    except Exception:
        return _BUSY

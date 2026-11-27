from __future__ import annotations
from .render import tk

def _bank(acct: str) -> str:
    return acct.split("-")[0]

def build_prompt(s) -> str:
    p = s.period
    lines = [f"You are a careful personal finance analyst. Period: {p.kind} {p.start} to {p.end}. "
             "Figures are in BDT (Tk). Give 4-6 short bullet insights: trends, anomalies, risks (e.g. high card "
             "utilization, upcoming dues vs available money), and one concrete suggestion. Do not invent numbers.",
             f"Spent {tk(s.outflow)}, received {tk(s.inflow)}."]
    lines += [f"Category {c}: {tk(v)}" for c, v in s.spend_by_category.items()]
    lines += [f"Top merchant {m}: {tk(v)}" for m, v in s.top_merchants[:8]]
    lines += [f"Card {_bank(c.account)}: available {tk(c.available)}, limit {tk(c.limit)}, utilization {c.utilization_pct}%"
              for c in s.card_status]
    lines += [f"Due {d.due_date} {_bank(d.account)}: {tk(d.amount_paisa)}" for d in s.upcoming_dues]
    lines += [f"Recurring {r.merchant} {tk(r.amount)} every {r.cadence_days} days" for r in s.recurring[:8]]
    return "\n".join(lines)

def narrate(s, gemini):
    if gemini is None:
        return None
    try:
        return gemini.ask(build_prompt(s)) or None
    except Exception:
        return None


# ---- Telegram briefing: speaks like the owner's own financial-analyst employee ----
_WHEN = {"daily": "today", "weekly": "this past week", "monthly": "this past month",
         "quarterly": "this past quarter", "yearly": "this past year"}

def _facts(s, alerts) -> list[str]:
    f = build_prompt(s).split("\n")[1:]
    f += [f"Alert: {a}" for a in (alerts or [])]
    if s.unparsed_count:
        f.append(f"{s.unparsed_count} messages could not be read by my parser")
    return f

def briefing_prompt(s, alerts=None) -> str:
    p = s.period
    return ("You are my personal financial analyst - my employee - writing me a short Telegram message. "
            "I am your boss. Speak in first person ('I', 'I noticed', 'I'd suggest'), warm but professional, "
            "like a trusted employee reporting in. Plain text only: no markdown, no tables, no bullet dumps, no headings. "
            f"Cover the {p.kind} period {p.start} to {p.end} ({_WHEN.get(p.kind, 'this period')}). "
            "Structure: one greeting line; the headline (spent vs received) in one sentence; 2-3 insights that matter "
            "(biggest category or merchant, anything unusual, card utilization); then what needs my attention "
            "(upcoming dues with dates, alerts, missing data), ending with one concrete recommendation. "
            "Maximum 150 words. Use only the figures below, in BDT as 'Tk'; never invent numbers; "
            "no investment advice.\n\nFACTS:\n" + "\n".join(_facts(s, alerts)))

def _greet(now_hour: int | None = None) -> str:
    from datetime import datetime
    h = datetime.now().hour if now_hour is None else now_hour
    return "Good morning, boss." if h < 12 else "Good afternoon, boss." if h < 18 else "Good evening, boss."

def fallback_briefing(s, alerts=None, hour=None) -> str:
    p = s.period
    when = _WHEN.get(p.kind, "this period")
    L = [f"{_greet(hour)} Here's my {p.kind} read on your money.", ""]
    if not s.outflow and not s.inflow:
        L.append(f"I don't see any transactions {when}.")
    else:
        L.append(f"{when.capitalize()} I recorded {tk(s.outflow)} going out and {tk(s.inflow)} coming in.")
        if s.top_merchants:
            m, v = s.top_merchants[0]
            cat = next(iter(s.spend_by_category.items()), None)
            extra = f", and {cat[0]} was the biggest category at {tk(cat[1])}" if cat else ""
            L.append(f"Most of it went to {m} ({tk(v)}){extra}.")
    hot = [c for c in s.card_status if c.utilization_pct is not None and c.utilization_pct >= 70]
    for c in hot:
        L.append(f"I'm watching the {_bank(c.account)} card - it's {c.utilization_pct}% used.")
    ask = []
    for d in s.upcoming_dues:
        ask.append(f"{_bank(d.account)} payment of {tk(d.amount_paisa)} is due on {d.due_date:%d %b %Y}")
    ask += [a.lstrip("⚠️⏰🔔 ") for a in (alerts or [])]
    if s.unparsed_count:
        ask.append(f"{s.unparsed_count} messages I couldn't read - I'll flag them for review")
    if ask:
        L += ["", "What needs your attention:"] + [f"- {a}" for a in ask]
    L += ["", "I've attached the full ledger if you want to check my numbers."]
    return "\n".join(L)

def briefing(s, gemini, alerts=None) -> str:
    if gemini is not None:
        try:
            t = (gemini.ask(briefing_prompt(s, alerts)) or "").strip()
            if t:
                if s.unparsed_count:
                    t += f"\n\n⚠️ {s.unparsed_count} messages could not be parsed."
                return t
        except Exception:
            pass
    return fallback_briefing(s, alerts)

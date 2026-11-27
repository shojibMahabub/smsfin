from __future__ import annotations
import csv
import io
from datetime import date

def tk(p) -> str:
    return "n/a" if p is None else f"Tk {p / 100:,.2f}"

def _d(d: date) -> str:
    return d.strftime("%d %b %Y")

def report_text(s, narrative) -> str:
    p = s.period
    span = _d(p.start) if p.start == p.end else f"{_d(p.start)} – {_d(p.end)}"
    L = [f"📊 {p.kind.title()} report · {span}", "",
         f"Spent: {tk(s.outflow)}   Received: {tk(s.inflow)}"]
    if s.spend_by_category:
        L += ["", "By category:"] + [f"• {c}: {tk(v)}" for c, v in s.spend_by_category.items()]
    if s.top_merchants:
        L += ["", "Top merchants:"] + [f"• {m}: {tk(v)}" for m, v in s.top_merchants[:5]]
    if s.card_status:
        L += ["", "Cards:"]
        for c in s.card_status:
            u = f", {c.utilization_pct}% used" if c.utilization_pct is not None else ""
            L.append(f"• {c.account}: available {tk(c.available)}" + (f" of {tk(c.limit)}" if c.limit else "") + u)
    if s.upcoming_dues:
        L += ["", "Upcoming dues:"]
        for d in s.upcoming_dues:
            mn = f" (min {tk(d.min_paisa)})" if d.min_paisa else ""
            L.append(f"• {_d(d.due_date)} — {d.account}: {tk(d.amount_paisa)}{mn} {d.note}".rstrip())
    if s.recurring:
        L += ["", "Recurring:"] + [f"• {r.merchant} {tk(r.amount)} every {r.cadence_days}d, next ~{_d(r.next_expected)}"
                                   for r in s.recurring[:8]]
    if narrative:
        L += ["", "🧠 Analyst:", narrative]
    if s.unparsed_count:
        L += ["", f"⚠️ {s.unparsed_count} messages could not be parsed."]
    return "\n".join(L)

def ledger_csv(s) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["account", "ts", "kind", "merchant", "category", "direction", "amount_tk", "signed_amount_tk", "balance_tk"])
    for r in s.ledger_rows:
        d = r.get("direction", -1)
        w.writerow([r["account"], r["ts"], r["kind"], r["merchant"], r["category"], "in" if d > 0 else "out",
                    r["amount"] / 100, d * r["amount"] / 100,
                    "" if r["balance"] is None else r["balance"] / 100])
    return buf.getvalue().encode("utf-8")

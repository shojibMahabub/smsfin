from __future__ import annotations
import json
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from . import analytics as an
from .alerts import compute_alerts
from .categorize import categorize
from .models import effective_direction
from .gaps import find_gaps

SPEND = ("purchase", "payment", "withdrawal", "fee")
TEMPLATE = Path(__file__).with_name("dashboard.html")


def _tk(p):
    return None if p is None else round(p / 100)


def build_data(conn, today: date, now: datetime, limits=None, budgets=None, extra_dues=None) -> dict:
    months = defaultdict(lambda: {"spent": 0, "received": 0, "cats": defaultdict(int)})
    for ts, amt, kind, merchant in conn.execute("select ts, amount_paisa, kind, merchant from txn order by ts"):
        m = months[ts[:7]]
        if kind == "credit":
            m["received"] += amt
        elif kind in SPEND:
            cat = categorize(conn, merchant, None, ts, amt)
            if cat != "Transfers":
                m["spent"] += amt
                m["cats"][cat] += amt
    mlist = [{"m": k, "spent": _tk(v["spent"]), "received": _tk(v["received"]),
              "cats": {c: _tk(a) for c, a in sorted(v["cats"].items(), key=lambda kv: -kv[1])}}
             for k, v in sorted(months.items())][-25:]
    s = an.summarize(conn, an.Period("monthly", today.replace(day=1), today), limits=limits, as_of=today,
                     extra_dues=extra_dues)
    cards = [{"account": c.account, "available": _tk(c.available), "limit": _tk(c.limit), "usedPct": c.utilization_pct}
             for c in s.card_status]
    dues = [{"account": d.account, "date": d.due_date.isoformat(), "amount": _tk(d.amount_paisa), "min": _tk(d.min_paisa)}
            for d in s.upcoming_dues]
    recent = []
    for acct, ts, amt, merchant in conn.execute(
            f"select account, ts, amount_paisa, merchant from txn where kind in {SPEND} order by ts desc limit 120"):
        cat = categorize(conn, merchant, None, ts, amt)
        if cat != "Transfers" and len(recent) < 40:
            recent.append({"ts": ts[:16].replace("T", " "), "account": acct, "merchant": merchant,
                           "category": cat, "amount": _tk(amt)})
    alerts = compute_alerts(conn, today, budgets or {}) + [g for g in find_gaps(conn, today) if g.startswith("⏰")]
    return {"generated": now.strftime("%d %b %Y %H:%M"), "months": mlist, "cards": cards, "dues": dues,
            "recent": recent, "alerts": alerts, "gaps": find_gaps(conn, today)}


def all_txns(conn) -> list:
    """Every transaction, typed for client-side filtering: spend / income / transfer, with its original SMS."""
    out = []
    for acct, ts, amt, kind, merchant, source, dirn, sender, sts, body in conn.execute(
            "select t.account, t.ts, t.amount_paisa, t.kind, t.merchant, t.source, t.direction, s.sender, s.ts, s.body "
            "from txn t left join sms_raw s on s.raw_id = coalesce("
            "(select sms_raw_id from txn_sms where txn_raw_id = t.raw_id limit 1), t.raw_id) order by t.ts desc"):
        cat = categorize(conn, merchant, None, ts, amt) if kind in SPEND else ""
        typ = "income" if kind == "credit" else "spend" if kind in SPEND and cat != "Transfers" else "transfer"
        out.append({"ts": ts[:16].replace("T", " "), "account": acct, "merchant": merchant,
                    "category": cat if typ == "spend" else "", "type": typ, "amount": round(amt / 100),
                    "raw_ts": ts, "paisa": amt, "editable": kind in SPEND, "cat_now": cat,
                    "source": source, "dir": effective_direction(kind, merchant, dirn or 0), "sms": {"sender": sender, "ts": sts[:16].replace("T", " "), "body": body} if body else None})
    return out


def render_html(data: dict, template: str | None = None) -> str:
    html = template if template is not None else TEMPLATE.read_text(encoding="utf-8")
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    inject = f"<script>window.DATA={blob};</script>"
    i = html.find("<script")
    return html[:i] + inject + html[i:] if i >= 0 else html + inject

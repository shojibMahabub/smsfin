from __future__ import annotations
import statistics
from datetime import date, datetime, timedelta
from .categorize import categorize
from .render import tk

SPEND = "('purchase','payment','withdrawal','fee')"


def _spend_rows(conn, start: date, end_excl: date):
    return conn.execute(
        f"select account, ts, amount_paisa, merchant from txn where kind in {SPEND} and ts >= ? and ts < ? order by ts",
        (start.isoformat(), end_excl.isoformat())).fetchall()


def compute_alerts(conn, today: date, budgets: dict, due_warn_days: int = 5,
                   large_min_paisa: int = 200000, large_multiple: float = 3.0) -> list:
    out = []
    # 1. month-to-date budgets
    spent: dict = {}
    for _, ts, amt, merchant in _spend_rows(conn, today.replace(day=1), today + timedelta(days=1)):
        cat = categorize(conn, merchant, None, ts, amt)
        if cat != "Transfers":
            spent[cat] = spent.get(cat, 0) + amt
    for cat in sorted(budgets):
        b, s = budgets[cat], spent.get(cat, 0)
        if b <= 0:
            continue
        if s >= b:
            out.append(f"🚨 {cat} budget exceeded: {tk(s)} of {tk(b)}")
        elif s * 100 >= b * 80:
            out.append(f"⚠️ {cat} at {s * 100 // b}% of budget: {tk(s)} of {tk(b)}")
    # 2. upcoming dues
    horizon = today + timedelta(days=due_warn_days)
    seen = set()
    for acct, d, amt, mn in conn.execute("select account, due_date, amount_paisa, min_paisa from due "
                                         "where due_date is not null order by due_date, account, source"):
        dd = date.fromisoformat(d)
        if (acct, dd) in seen:  # statement PDF and SMS both report the same due date
            continue
        seen.add((acct, dd))
        if today <= dd <= horizon:
            n = (dd - today).days
            when = "due today" if n == 0 else f"due in {n} day(s)"
            line = f"📅 {acct} {when} ({dd:%d %b})"
            if amt is not None:
                line += f": {tk(amt)}"
                if mn is not None:
                    line += f" (min {tk(mn)})"
            out.append(line)
    # 3. unusually large charges (today / yesterday) vs the account's own 90-day median
    for acct, ts, amt, merchant in _spend_rows(conn, today - timedelta(days=1), today + timedelta(days=1)):
        if amt < large_min_paisa or categorize(conn, merchant, None, ts, amt) == "Transfers":
            continue
        day = datetime.fromisoformat(ts).date()
        prior = [a for ac, t2, a, m in _spend_rows(conn, day - timedelta(days=90), day)
                 if ac == acct and categorize(conn, m, None, t2, a) != "Transfers"]
        if len(prior) >= 5 and amt >= large_multiple * statistics.median(prior):
            out.append(f"💸 Large charge: {merchant} {tk(amt)} on {acct}")
    return out

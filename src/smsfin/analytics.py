from __future__ import annotations
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Optional
from .models import effective_direction
from .categorize import categorize, prewarm
from .models import Due

SPEND_KINDS = ("purchase", "payment", "withdrawal", "fee")

@dataclass(frozen=True)
class Period:
    kind: str
    start: date
    end: date

@dataclass
class CardStatus:
    account: str
    balance: Optional[int]
    available: Optional[int]
    limit: Optional[int]
    utilization_pct: Optional[float]

@dataclass
class Recurring:
    merchant: str
    amount: int
    cadence_days: int
    next_expected: date

@dataclass
class Summary:
    period: Period
    spend_by_category: dict = field(default_factory=dict)
    top_merchants: list = field(default_factory=list)
    inflow: int = 0
    outflow: int = 0
    ledger_rows: list = field(default_factory=list)
    card_status: list = field(default_factory=list)
    upcoming_dues: list = field(default_factory=list)
    recurring: list = field(default_factory=list)
    unparsed_count: int = 0

def period_before(kind: str, as_of: date) -> Period:
    if kind == "daily":
        d = as_of - timedelta(days=1)
        return Period(kind, d, d)
    if kind == "weekly":
        monday = as_of - timedelta(days=as_of.weekday())
        return Period(kind, monday - timedelta(days=7), monday - timedelta(days=1))
    if kind == "monthly":
        first = as_of.replace(day=1)
        end = first - timedelta(days=1)
        return Period(kind, end.replace(day=1), end)
    if kind == "quarterly":
        qstart = date(as_of.year, 3 * ((as_of.month - 1) // 3) + 1, 1)
        end = qstart - timedelta(days=1)
        return Period(kind, date(end.year, 3 * ((end.month - 1) // 3) + 1, 1), end)
    if kind == "yearly":
        return Period(kind, date(as_of.year - 1, 1, 1), date(as_of.year - 1, 12, 31))
    raise ValueError(kind)

def _rows(conn, start: date, end: date):
    lo, hi = datetime.combine(start, datetime.min.time()).isoformat(), \
        datetime.combine(end + timedelta(days=1), datetime.min.time()).isoformat()
    return conn.execute("select account, ts, amount_paisa, kind, merchant, balance_paisa, direction from txn "
                        "where ts >= ? and ts < ? order by ts", (lo, hi)).fetchall()

def _recurring(conn, as_of: date):
    groups = defaultdict(list)
    for acct, ts, amt, kind, merchant, _ in conn.execute(
            "select account, ts, amount_paisa, kind, merchant, balance_paisa from txn "
            "where kind in ('purchase','payment') order by ts"):
        groups[(merchant, amt)].append(datetime.fromisoformat(ts).date())
    out = []
    for (m, amt), days in groups.items():
        days = sorted(set(days))
        if len(days) < 3:
            continue
        gaps = [(b - a).days for a, b in zip(days, days[1:])]
        cad = int(statistics.median(gaps))
        if 1 <= cad <= 40:
            out.append(Recurring(m, amt, cad, days[-1] + timedelta(days=cad)))
    return sorted(out, key=lambda r: r.next_expected)

def summarize(conn, period: Period, limits: Optional[dict] = None, as_of: Optional[date] = None,
              extra_dues: Optional[list] = None, horizon_days: int = 45, gemini=None) -> Summary:
    as_of = as_of or date.today()
    limits = limits or {}
    s = Summary(period)
    prewarm(conn, gemini)
    cats, merchants = defaultdict(int), defaultdict(int)
    for acct, ts, amt, kind, merchant, bal, dirn in _rows(conn, period.start, period.end):
        cat = categorize(conn, merchant, gemini, ts, amt) if kind in SPEND_KINDS else None
        s.ledger_rows.append({"account": acct, "ts": ts, "amount": amt, "kind": kind,
                              "merchant": merchant, "category": cat or "", "balance": bal,
                              "direction": effective_direction(kind, merchant, dirn or 0)})
        if kind in SPEND_KINDS and cat != "Transfers":
            cats[cat] += amt
            merchants[merchant] += amt
            s.outflow += amt
        elif kind == "credit":
            s.inflow += amt
    s.spend_by_category = dict(sorted(cats.items(), key=lambda kv: -kv[1]))
    s.top_merchants = sorted(merchants.items(), key=lambda kv: -kv[1])[:10]
    end_iso = datetime.combine(period.end + timedelta(days=1), datetime.min.time()).isoformat()
    for (acct,) in conn.execute("select distinct account from card_state").fetchall():
        r = conn.execute("select balance_paisa, available_paisa, limit_paisa from card_state "
                         "where account=? and ts < ? and available_paisa is not null order by ts desc limit 1",
                         (acct, end_iso)).fetchone()
        if not r:
            continue
        lr = conn.execute("select limit_paisa from card_state where account=? and limit_paisa is not null "
                          "order by ts desc limit 1", (acct,)).fetchone()
        r = (r[0], r[1], r[2] or (lr[0] if lr else None))
        lim = limits.get(acct) or r[2]
        util = round((lim - r[1]) / lim * 100, 1) if lim and r[1] is not None else None
        s.card_status.append(CardStatus(acct, r[0], r[1], lim, util))
    dues = [Due(a, date.fromisoformat(d), amt, mn, src, note) for a, d, amt, mn, src, note in
            conn.execute("select account, due_date, amount_paisa, min_paisa, source, note from due")]
    dues += list(extra_dues or [])
    uniq = {}
    for d in dues:  # PDF and SMS can both report one due date: keep the first (PDF sorts after SMS only by source name)
        uniq.setdefault((d.account, d.due_date), d)
    dues = list(uniq.values())
    s.upcoming_dues = sorted([d for d in dues if as_of <= d.due_date <= as_of + timedelta(days=horizon_days)],
                             key=lambda d: d.due_date)
    s.recurring = _recurring(conn, as_of)
    s.unparsed_count = conn.execute("select count(*) from unparsed").fetchone()[0]
    return s

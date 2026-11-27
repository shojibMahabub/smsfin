from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from . import analytics as an, analyst, render

CAPS = {"daily": 7, "weekly": 4, "monthly": 3, "quarterly": 2, "yearly": 1}
KINDS = ["daily", "weekly", "monthly", "quarterly", "yearly"]

@dataclass
class Plan:
    backfill: bool
    periods: list = field(default_factory=list)

def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))

def _logged(conn, p) -> bool:
    return conn.execute("select 1 from report_log where kind=? and period_start=? and period_end=?",
                        (p.kind, p.start.isoformat(), p.end.isoformat())).fetchone() is not None

def _latest(kind: str, now: datetime, cfg):
    today = now.date()
    if kind == "daily":
        d = today if now.time() >= _hm(cfg.schedule["daily"]) else today - timedelta(days=1)
        return an.Period("daily", d, d)
    p = an.period_before(kind, today)
    if today == p.end + timedelta(days=1) and now.time() < _hm(cfg.schedule["weekly"]):
        return an.period_before(kind, today - timedelta(days=1)) if kind != "daily" else p
    return p

def _prev(p: an.Period) -> an.Period:
    return an.period_before(p.kind, p.start) if p.kind != "daily" else an.Period("daily", p.start - timedelta(days=1), p.start - timedelta(days=1))

def plan(conn, now: datetime, cfg) -> Plan:
    if conn.execute("select count(*) from report_log").fetchone()[0] == 0:
        return Plan(True, [])
    first = conn.execute("select min(ts) from txn").fetchone()[0]
    first_day = datetime.fromisoformat(first).date() if first else date.max
    out = []
    for kind in KINDS:
        p, todo = _latest(kind, now, cfg), []
        while len(todo) < CAPS[kind] and p.end >= first_day and not _logged(conn, p):
            todo.append(p)
            p = _prev(p)
        out += list(reversed(todo))
    return Plan(False, out)

def _log(conn, p, now):
    conn.execute("insert or ignore into report_log values (?,?,?,?)",
                 (p.kind, p.start.isoformat(), p.end.isoformat(), now.isoformat()))
    conn.commit()

def _extra_dues(cfg, as_of: date):
    day = getattr(cfg, "ebl_due_day", None)
    if not day:
        return []
    from .models import Due
    y, m = as_of.year, as_of.month
    d = date(y, m, min(day, 28))
    if d < as_of:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        d = date(y, m, min(day, 28))
    return [Due("EBL", d, None, None, "settings", "EBL card payment due")]

def _report(conn, cfg, p, now, gemini):
    s = an.summarize(conn, p, limits=cfg.card_limits, as_of=now.date(), extra_dues=_extra_dues(cfg, now.date()), gemini=gemini)
    al = []
    if p.kind == "daily":
        from .alerts import compute_alerts
        from .gaps import find_gaps
        al = compute_alerts(conn, now.date(), getattr(cfg, "budgets", {})) + [
            g for g in find_gaps(conn, now.date()) if g.startswith("⏰")]
    text = analyst.briefing(s, gemini, alerts=al)
    return text, [(f"ledger_{p.kind}_{p.start}.csv", render.ledger_csv(s))]

def backfill_text(conn, cfg, now, gemini):
    first = conn.execute("select min(ts) from txn").fetchone()[0]
    if not first:
        return "No transactions found yet.", []
    start = datetime.fromisoformat(first).date()
    lines = [f"📚 Full history report · {start:%d %b %Y} – {now:%d %b %Y}", ""]
    def sect(title, periods):
        lines.append(title)
        for p in periods:
            s = an.summarize(conn, p, as_of=now.date())
            lines.append(f"• {p.start:%b %Y}" if p.kind != "yearly" else f"• {p.start.year}")
            lines[-1] += f"  spent {render.tk(s.outflow)} · received {render.tk(s.inflow)}"
        lines.append("")
    months, d = [], start.replace(day=1)
    while d <= now.date():
        nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
        months.append(an.Period("monthly", d, min(nxt - timedelta(days=1), now.date())))
        d = nxt
    quarters, seen = [], set()
    for m in months:
        q = (m.start.year, (m.start.month - 1) // 3)
        if q not in seen:
            seen.add(q)
            qs = date(q[0], q[1] * 3 + 1, 1)
            qe = (date(q[0] + (q[1] == 3), (q[1] * 3 + 4 - 1) % 12 + 1, 1)) - timedelta(days=1)
            quarters.append(an.Period("quarterly", qs, min(qe, now.date())))
    years = [an.Period("yearly", date(y, 1, 1), min(date(y, 12, 31), now.date())) for y in range(start.year, now.year + 1)]
    last = an.summarize(conn, an.Period("daily", now.date(), now.date()), as_of=now.date())
    lines += [f"Today so far: spent {render.tk(last.outflow)} · received {render.tk(last.inflow)}", ""]
    sect("Monthly", months)
    lines.append("Quarterly")
    for p in quarters:
        s = an.summarize(conn, p, as_of=now.date())
        lines.append(f"• Q{(p.start.month - 1) // 3 + 1} {p.start.year}  spent {render.tk(s.outflow)} · received {render.tk(s.inflow)}")
    lines.append("")
    sect("Yearly", years)
    full = an.Period("yearly", start, now.date())
    text, files = _report(conn, cfg, full, now, gemini)
    return "\n".join(lines) + "\n" + text, files

def execute(conn, cfg, now: datetime, send, gemini) -> int:
    pl = plan(conn, now, cfg)
    sent = 0
    if pl.backfill:
        text, files = backfill_text(conn, cfg, now, gemini)
        send(text, files)
        for kind in KINDS:
            _log(conn, _latest(kind, now, cfg), now)
        return 1
    for p in pl.periods:
        text, files = _report(conn, cfg, p, now, gemini)
        send(text, files)
        _log(conn, p, now)
        sent += 1
    return sent

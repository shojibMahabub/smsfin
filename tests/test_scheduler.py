from datetime import date, datetime
from types import SimpleNamespace
import pytest
from smsfin import db, scheduler, analytics as an
from smsfin.models import Txn

CFG = SimpleNamespace(schedule={"daily": "21:00", "weekly": "09:00"}, card_limits={}, ebl_due_day=None)
NOW = datetime(2026, 11, 26, 22, 0)

def log(conn, kind, start, end):
    conn.execute("insert into report_log values (?,?,?,?)", (kind, start.isoformat(), end.isoformat(), "x"))

def seeded():
    c = db.open(":memory:")
    db.upsert_txn(c, Txn("sms", "A", datetime(2026, 10, 1), 100, "purchase", "m", None, None, "1"))
    return c

def test_first_run_returns_backfill():
    plan = scheduler.plan(seeded(), NOW, CFG)
    assert plan.backfill is True and plan.periods == []

def test_catch_up_after_days_off():
    c = seeded()
    log(c, "daily", date(2026, 11, 20), date(2026, 11, 20))
    log(c, "weekly", date(2026, 11, 9), date(2026, 11, 15))
    log(c, "monthly", date(2026, 10, 1), date(2026, 10, 31))
    log(c, "quarterly", date(2026, 7, 1), date(2026, 9, 30))
    log(c, "yearly", date(2025, 1, 1), date(2025, 12, 31))
    p = scheduler.plan(c, NOW, CFG).periods
    days = [x.start for x in p if x.kind == "daily"]
    assert days == [date(2026, 11, d) for d in range(21, 27)]
    assert [x.start for x in p if x.kind == "weekly"] == [date(2026, 11, 16)]
    assert not [x for x in p if x.kind in ("monthly", "quarterly")]

def test_before_daily_time_reports_yesterday_only():
    c = seeded(); log(c, "daily", date(2026, 11, 24), date(2026, 11, 24))
    p = scheduler.plan(c, datetime(2026, 11, 26, 8, 0), CFG).periods
    assert [x.start for x in p if x.kind == "daily"] == [date(2026, 11, 25)]

def test_rerun_same_day_sends_nothing():
    c = seeded(); log(c, "daily", date(2026, 11, 1), date(2026, 11, 1))
    sent = []
    scheduler.execute(c, CFG, NOW, lambda t, f: sent.append(t), None)
    n = len(sent); assert n > 0
    scheduler.execute(c, CFG, NOW, lambda t, f: sent.append(t), None)
    assert len(sent) == n

def test_report_logged_only_after_send_success():
    c = seeded(); log(c, "daily", date(2026, 11, 1), date(2026, 11, 1))
    before = c.execute("select count(*) from report_log").fetchone()[0]
    def bad(t, f): raise RuntimeError("telegram down")
    with pytest.raises(RuntimeError):
        scheduler.execute(c, CFG, NOW, bad, None)
    assert c.execute("select count(*) from report_log").fetchone()[0] == before

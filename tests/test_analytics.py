from datetime import date, datetime, timedelta
from smsfin import analytics as an, db
from smsfin.models import Txn, Due, CardState

def tx(day, amt, merchant, kind="purchase", acct="NRB-1001", n=[0]):
    n[0] += 1
    return Txn("sms", acct, datetime(2026, 8, day, 12, 0), amt, kind, merchant, None, None, f"r{n[0]}")

def seeded():
    c = db.open(":memory:")
    for t in [tx(1, 100000, "DOMINOS"), tx(2, 50000, "DOMINOS"), tx(2, 200000, "Daraz Bangladesh"),
              tx(3, 300000, "NRBCLICK"), tx(3, 300000, "x", kind="transfer", acct="DHAKA"),
              tx(4, 700000, "salary", kind="credit", acct="DHAKA")]:
        db.upsert_txn(c, t)
    return c

def test_category_totals_exact_and_transfers_excluded():
    s = an.summarize(seeded(), an.Period("monthly", date(2026, 8, 1), date(2026, 8, 31)), as_of=date(2026, 9, 1))
    assert s.spend_by_category == {"Shopping": 200000, "Food": 150000}
    assert s.outflow == 350000 and s.inflow == 700000
    assert s.top_merchants[0] == ("Daraz Bangladesh", 200000)

def test_utilization():
    c = seeded()
    c.execute("insert into card_state values('NRB-1001','2026-08-05T00:00:00',null,2500000,null)")
    s = an.summarize(c, an.Period("monthly", date(2026, 8, 1), date(2026, 8, 31)),
                     limits={"NRB-1001": 10000000}, as_of=date(2026, 9, 1))
    cs = s.card_status[0]
    assert cs.available == 2500000 and cs.limit == 10000000 and cs.utilization_pct == 75.0

def test_recurring_detects_daily_10tk_bkash():
    c = db.open(":memory:")
    for d in range(1, 11):
        db.upsert_txn(c, tx(d, 1000, "As Sunnah Foundation", kind="payment", acct="BKASH"))
    s = an.summarize(c, an.Period("daily", date(2026, 8, 10), date(2026, 8, 10)), as_of=date(2026, 8, 11))
    r = s.recurring[0]
    assert (r.merchant, r.amount, r.cadence_days) == ("As Sunnah Foundation", 1000, 1)
    assert r.next_expected == date(2026, 8, 11)

def test_due_dates_sorted_and_past_dues_excluded():
    c = db.open(":memory:")
    for d in (date(2026, 9, 20), date(2026, 9, 5), date(2026, 8, 1)):
        c.execute("insert into due values('A',?,1,1,'sms','')", (d.isoformat(),))
    s = an.summarize(c, an.Period("daily", date(2026, 9, 1), date(2026, 9, 1)), as_of=date(2026, 9, 1))
    assert [d.due_date for d in s.upcoming_dues] == [date(2026, 9, 5), date(2026, 9, 20)]

def test_period_before_quarterly():
    p = an.period_before("quarterly", date(2026, 11, 26))
    assert (p.start, p.end) == (date(2026, 7, 1), date(2026, 9, 30))
    w = an.period_before("weekly", date(2026, 11, 26))
    assert (w.start, w.end) == (date(2026, 11, 16), date(2026, 11, 22))
    assert an.period_before("monthly", date(2026, 1, 3)).start == date(2025, 12, 1)
    assert an.period_before("yearly", date(2026, 3, 3)).end == date(2025, 12, 31)
    assert an.period_before("daily", date(2026, 11, 26)).start == date(2026, 11, 25)

from datetime import date
from smsfin import db
from smsfin.alerts import compute_alerts

def _txn(c, acct, ts, amt, merchant, kind="purchase"):
    c.execute("insert into txn(source,account,ts,amount_paisa,kind,merchant,balance_paisa,ref,raw_id) values('sms',?,?,?,?,?,null,null,?)",
              (acct, ts, amt, kind, merchant, f"{acct}{ts}{amt}"))

def _conn(tmp_path):
    return db.open(tmp_path / "t.db")

def test_budget_due_and_large(tmp_path):
    c = _conn(tmp_path)
    for i in range(6):
        _txn(c, "NRB-1001", f"2026-10-{10 + i:02d}T12:00:00", 50000, "TURFA FOODS")
    _txn(c, "NRB-1001", "2026-11-10T12:00:00", 850000, "TURFA FOODS")
    _txn(c, "NRB-1001", "2026-11-26T09:00:00", 900000, "GADGET GEAR DHAKA BD")
    _txn(c, "NRB-1001", "2026-11-26T10:00:00", 900000, "BKASH LIMITED DHAKA BD")  # transfer: ignored
    c.execute("insert into due values('EBL-1004','2026-11-29',6932561,207977,'sms','bill')")
    c.execute("insert into due values('EBL-1004','2026-11-20',100,null,'sms','old')")
    c.commit()
    out = compute_alerts(c, date(2026, 11, 27), {"Food": 1000000})
    assert any(l.startswith("⚠️ Food at 85%") for l in out)
    assert any("EBL-1004 due in 2 day(s)" in l and "min" in l for l in out)
    assert not any("old" in l or "20 Nov" in l for l in out)
    assert sum(l.startswith("💸") for l in out) == 1 and any("GADGET GEAR" in l for l in out)

def test_exceeded_and_none(tmp_path):
    c = _conn(tmp_path)
    assert compute_alerts(c, date(2026, 11, 27), {"Food": 100}) == []
    _txn(c, "A", "2026-11-05T12:00:00", 20000, "TURFA FOODS"); c.commit()
    assert compute_alerts(c, date(2026, 11, 27), {"Food": 10000})[0].startswith("🚨 Food budget exceeded")

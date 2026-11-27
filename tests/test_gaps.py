from datetime import date
from smsfin import db
from smsfin.gaps import find_gaps

def _t(c, ts):
    c.execute("insert into txn(source,account,ts,amount_paisa,kind,merchant,balance_paisa,ref,raw_id) values('sms','A',?,1,'purchase','m',null,null,?)", (ts, ts)); c.commit()

def test_gap_and_stale(tmp_path):
    c = db.open(tmp_path / "t.db")
    assert find_gaps(c, date(2026, 11, 27)) == []
    for ts in ("2025-12-30T10:00:00", "2026-02-03T10:00:00", "2026-02-04T10:00:00"):
        _t(c, ts)
    out = find_gaps(c, date(2026, 2, 5))
    assert len(out) == 1 and "31 Dec 2025 – 02 Feb 2026 (34 days)" in out[0]
    out = find_gaps(c, date(2026, 2, 20))
    assert out[-1].startswith("⏰ No SMS received since 04 Feb 2026")

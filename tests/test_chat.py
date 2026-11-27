from datetime import date
from smsfin import db
from smsfin.chat import answer, build_context

def test_context_and_answer(tmp_path):
    c = db.open(tmp_path / "t.db")
    for i, (ts, amt, kind, m) in enumerate([("2026-10-05T10:00:00", 150000, "purchase", "TURFA FOODS"),
                                           ("2026-10-06T10:00:00", 900000, "purchase", "BKASH LIMITED DHAKA BD"),
                                           ("2026-10-07T10:00:00", 5000000, "credit", "Salary")]):
        c.execute("insert into txn(source,account,ts,amount_paisa,kind,merchant,balance_paisa,ref,raw_id) values('sms','A',?,?,?,?,null,null,?)", (ts, amt, kind, m, str(i)))
    c.commit()
    ctx = build_context(c, date(2026, 11, 27))
    assert "2026-10 spent=Tk 1,500.00 received=Tk 50,000.00" in ctx and "Food: Tk 1,500.00" in ctx
    assert answer(c, "food in October?", date(2026, 11, 27), lambda p: " ok ") == "ok"
    assert answer(c, "x", date(2026, 11, 27), lambda p: 1 / 0).startswith("Sorry")

from datetime import date, datetime
from smsfin import db
from smsfin.dashboard import build_data, render_html

def test_build_and_render(tmp_path):
    c = db.open(tmp_path / "t.db")
    for i, (ts, amt, kind, m) in enumerate([("2026-11-05T10:00:00", 150000, "purchase", "TURFA FOODS"),
                                           ("2026-11-06T10:00:00", 900000, "purchase", "BKASH LIMITED DHAKA BD"),
                                           ("2026-11-07T10:00:00", 5000000, "credit", "Salary</script>")]):
        c.execute("insert into txn(source,account,ts,amount_paisa,kind,merchant,balance_paisa,ref,raw_id) values('sms','A',?,?,?,?,null,null,?)", (ts, amt, kind, m, str(i)))
    c.commit()
    d = build_data(c, date(2026, 11, 27), datetime(2026, 11, 27, 1, 0))
    assert d["months"][-1] == {"m": "2026-11", "spent": 1500, "received": 50000, "cats": {"Food": 1500}}
    assert len(d["recent"]) == 1
    html = render_html(d, "<html><script>x()</script></html>")
    assert html.index("window.DATA") < html.index("x()") and "</script></script>" not in html


def test_transfer_direction(tmp_path):
    from smsfin.dashboard import all_txns
    from smsfin.models import Txn
    c = db.open(tmp_path / "d.db")
    rows = [("1", "Card payment received", 0), ("2", "NexusPay- NPSB to X", 0), ("3", "Odd", 1), ("4", "Card installment repayment", 0)]
    for rid, m, d in rows:
        db.upsert_txn(c, Txn("pdf", "A", datetime(2026, 11, 1), 1000, "transfer", m, None, None, rid, d))
    got = {t["merchant"]: t["dir"] for t in all_txns(c)}
    assert got == {"Card payment received": 1, "NexusPay- NPSB to X": -1, "Odd": 1, "Card installment repayment": 1}

def test_old_db_migrates(tmp_path):
    import sqlite3
    p = tmp_path / "old.db"
    o = sqlite3.connect(p)
    o.execute("create table txn(source text, account text, ts text, amount_paisa integer, kind text, merchant text, balance_paisa integer, ref text, raw_id text)")
    o.commit(); o.close()
    c = db.open(p)
    assert "direction" in [r[1] for r in c.execute("pragma table_info(txn)")]


def test_audit_fixes(tmp_path):
    from datetime import date, datetime
    from smsfin import db
    from smsfin.merge import ingest_sms, apply_pdf_txns
    from smsfin.models import Txn
    from smsfin._sms_row import SmsRow
    from smsfin.alerts import compute_alerts
    c = db.open(tmp_path / "a.db")
    b = ("Dear Sir, Your DBBL Cr. Card 411111****1002 has been credited (NexusPay- Bill Pay) "
         "by BDT 8,455.00 on 19/11/2026. HelpLine 16216")
    nrb = "You have purchased BDT 618.00 on 18:0{} 02.08.26 from SHWAPNO using card no.400000******1001. Balance: BDT 53 333.63. Helpline: 16568"
    ingest_sms(c, [SmsRow(datetime(2026, 11, 19, 13, 0), "16216", b),
                   SmsRow(datetime(2026, 8, 2, 18, 4), "NRB Bank", nrb.format(4)),
                   SmsRow(datetime(2026, 8, 2, 18, 5), "NRB Bank", nrb.format(5))])
    assert c.execute("select count(*) from txn where merchant='SHWAPNO'").fetchone()[0] == 1
    apply_pdf_txns(c, [Txn("pdf", "DBBL-1002", datetime(2026, 11, 19), 845500, "transfer", "Card payment received", None, None, "p:1")])
    assert [r[0] for r in c.execute("select source from txn where account='DBBL-1002'")] == ["pdf"]
    for src in ("pdf", "sms"):
        c.execute("insert into due values ('X','2026-11-20',100,10,?,'')", (src,))
    assert len([a for a in compute_alerts(c, date(2026, 11, 19), {}) if "due" in a]) == 1


def test_category_override(tmp_path):
    from datetime import datetime
    from smsfin import db
    from smsfin.categorize import categorize, set_override
    from smsfin.dashboard import all_txns
    from smsfin.models import Txn
    c = db.open(tmp_path / "o.db")
    for i, (ts, amt) in enumerate([(datetime(2026, 6, 25, 21, 32), 1000), (datetime(2026, 6, 26, 9, 0), 1000), (datetime(2026, 6, 27, 9, 0), 50000)]):
        db.upsert_txn(c, Txn("sms", "BKASH", ts, amt, "payment", "bKash Digital Loan repayment", None, None, f"r{i}"))
    assert categorize(c, "bKash Digital Loan repayment") == "Loans/Repayment"
    set_override(c, "amount", "bKash Digital Loan repayment", None, 1000, "Donation")
    cats = {t["paisa"]: t["category"] for t in all_txns(c)}
    assert cats[1000] == "Donation" and cats[50000] == "Loans/Repayment"
    set_override(c, "txn", "bKash Digital Loan repayment", "2026-06-27T09:00:00", 50000, "Other")
    assert [t["category"] for t in all_txns(c) if t["paisa"] == 50000] == ["Other"]
    set_override(c, "merchant", "bKash Digital Loan repayment", None, None, "Bills")
    assert categorize(c, "bKash Digital Loan repayment") == "Bills"
    set_override(c, "merchant", "bKash Digital Loan repayment", None, None, None)
    assert categorize(c, "bKash Digital Loan repayment") == "Loans/Repayment"

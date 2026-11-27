from datetime import datetime
from smsfin import db, merge
from smsfin._sms_row import SmsRow
from smsfin.models import Txn
from fixtures.sms_samples import S

def row(name, ts=datetime(2026, 8, 22, 13, 6)):
    s, b = S[name]
    return SmsRow(ts, s, b)

def count(conn, where="1=1"):
    return conn.execute(f"select count(*) from txn where {where}").fetchone()[0]

def test_statement_replaces_sms_duplicate():
    c = db.open(":memory:")
    merge.ingest_sms(c, [row("nrb_purchase")])
    pdf = Txn("pdf", "NRB-1001", datetime(2026, 8, 15), 520000, "purchase", "NRBCLICK DHAKA", None, None, "pdf1")
    merge.apply_pdf_txns(c, [pdf])
    assert count(c) == 1 and count(c, "source='pdf'") == 1

def test_bkash_payment_sms_not_double_counted_with_notice():
    c = db.open(":memory:")
    merge.ingest_sms(c, [row("bkash_pay"), row("bkash_ok_notice"), row("bkash_pay")])
    assert count(c) == 1

def test_transfer_pair_not_income():
    c = db.open(":memory:")
    merge.ingest_sms(c, [row("dbbl_transfer", datetime(2026, 10, 29, 19, 57)), row("dhaka_credit", datetime(2026, 10, 29, 19, 58))])
    assert count(c, "kind='transfer'") == 2 and count(c, "kind='credit'") == 0

def test_unparsed_counted():
    c = db.open(":memory:")
    stats = merge.ingest_sms(c, [row("nrb_garbled"), row("nrb_otp")])
    assert stats.unparsed == 1 and c.execute("select count(*) from unparsed").fetchone()[0] == 1

def test_same_txn_rules():
    a = Txn("sms", "NRB-1001", datetime(2026, 8, 15, 19, 20), 520000, "purchase", "NRBCLICK", None, None, "a")
    b = Txn("pdf", "NRB-1001", datetime(2026, 8, 16), 520000, "purchase", "NRBCLICK DHAKA", None, None, "b")
    assert merge.same_txn(a, b)
    assert not merge.same_txn(a, Txn("pdf", "NRB-1001", datetime(2026, 8, 20), 520000, "purchase", "NRBCLICK", None, None, "c"))
    assert not merge.same_txn(a, Txn("pdf", "NRB-1001", datetime(2026, 8, 15), 520001, "purchase", "NRBCLICK", None, None, "d"))


def test_pdf_wins_even_when_sms_is_ingested_again(tmp_path):
    from datetime import datetime
    from smsfin import db, merge
    from smsfin.models import Txn
    c = db.open(tmp_path / "t.db")
    sms = Txn("sms", "DBBL-1002", datetime(2026, 11, 4, 17, 48), 255543, "purchase", "CURSOR, AI POWE", None, None, "r1")
    pdf = Txn("pdf", "DBBL-1002", datetime(2026, 11, 4), 255543, "purchase", "CURSOR, AI POWERED IDE CURSOR.COM US", None, None, "p1")
    db.upsert_txn(c, pdf); db.upsert_txn(c, sms); c.commit()
    assert merge.drop_sms_duplicated_by_pdf(c) == 1
    assert c.execute("select count(*) from txn").fetchone()[0] == 1
    assert merge.drop_sms_duplicated_by_pdf(c) == 0


def test_duplicate_bank_notifications_collapse(tmp_path):
    from datetime import datetime
    from smsfin import db, merge
    from smsfin.models import Txn
    c = db.open(tmp_path / "t.db")
    d = datetime(2026, 11, 2)
    rows = [Txn("sms", "DHAKA", d, 13830000, "credit", "Cash at ISLAMPUR BRANCH", 13840625, None, "a"),
            Txn("sms", "DHAKA", d, 13830000, "transfer", "Dhaka Bank GO", 13840625, None, "b"),
            Txn("sms", "DHAKA", d, 13830000, "transfer", "Dhaka Bank GO", 10625, None, "c"),
            Txn("sms", "DHAKA", d, 13830000, "transfer", "Dhaka Bank GO", 10625, None, "d"),
            Txn("sms", "NRB-1001", d, 50000, "purchase", "X", 900000, None, "e"),
            Txn("sms", "NRB-1001", d, 50000, "purchase", "X", 850000, None, "f")]  # real repeat: different balance
    for r in rows:
        db.upsert_txn(c, r)
    c.commit()
    assert merge.drop_duplicate_notifications(c) == 2
    left = sorted(r[0] for r in c.execute("select raw_id from txn"))
    assert left == ["a", "c", "e", "f"]


def test_loose_merchant_match_keeps_pdf_row_and_links_sms(tmp_path):
    from datetime import datetime
    from smsfin import db, merge
    from smsfin.models import Txn
    c = db.open(tmp_path / "t.db")
    sms = Txn("sms", "DBBL-1002", datetime(2026, 11, 14, 13, 18), 40000, "transfer", "NexusPay-Top up", None, None, "s1")
    pdf = Txn("pdf", "DBBL-1002", datetime(2026, 11, 14), 40000, "transfer", "NexusPay- TopUp to 01700000000", None, None, "p1")
    c.execute("insert into sms_raw values('s1','2026-11-14T13:18:00','16216','Dear Sir ... NexusPay-Top up')")
    db.upsert_txn(c, sms); c.commit()
    merge.apply_pdf_txns(c, [pdf])
    rows = c.execute("select merchant, raw_id from txn").fetchall()
    assert rows == [("NexusPay- TopUp to 01700000000", "p1")]
    from smsfin.dashboard import all_txns
    t = all_txns(c)[0]
    assert t["merchant"].startswith("NexusPay- TopUp to") and "NexusPay-Top up" in t["sms"]["body"]


def test_refund_is_not_a_duplicate_of_purchase():
    from datetime import datetime
    from smsfin.merge import same_txn
    from smsfin.models import Txn
    buy = Txn("pdf", "A", datetime(2026, 11, 1), 50000, "purchase", "DARAZ", None, None, "p")
    refund = Txn("sms", "A", datetime(2026, 11, 1, 12), 50000, "credit", "DARAZ", None, None, "s")
    same_buy = Txn("sms", "A", datetime(2026, 11, 1, 12), 50000, "purchase", "DARAZ", None, None, "s2")
    assert not same_txn(refund, buy) and same_txn(same_buy, buy)

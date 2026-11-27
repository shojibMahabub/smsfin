from datetime import date, datetime
from smsfin.sms_parsers import parse_sms
from smsfin._sms_row import SmsRow
from smsfin.models import Txn, Due, CardState
from fixtures.sms_samples import S

def run(name, ts=datetime(2026, 8, 15, 12, 0)):
    sender, body = S[name]
    return parse_sms(SmsRow(ts, sender, body))

def one(res, cls):
    xs = [x for x in res if isinstance(x, cls)]
    assert len(xs) == 1, res
    return xs[0]

def test_nrb_purchase_space_thousands():
    t = one(run("nrb_purchase"), Txn)
    assert (t.amount_paisa, t.merchant, t.kind, t.account) == (520000, "NRBCLICK", "purchase", "NRB-1001")
    assert t.ts == datetime(2026, 8, 15, 19, 20)
    assert one(run("nrb_purchase"), CardState).available_paisa == 4393220

def test_nrb_mail_order():
    t = one(run("nrb_mail"), Txn)
    assert t.amount_paisa == 57200 and t.merchant.startswith("Foodpanda")

def test_nrb_bill_due():
    d = one(run("nrb_bill"), Due)
    assert (d.amount_paisa, d.min_paisa, d.due_date, d.account) == (21857717, 2138038, date(2026, 9, 6), "NRB-1001")

def test_ignored_and_unparsed():
    for n in ("nrb_otp", "nrb_promo", "dbbl_otp", "domino", "bkash_otp", "ebl_notice"):
        assert run(n) == [], n
    assert run("nrb_garbled") is None

def test_dbbl():
    r = run("dbbl_purchase")
    t = one(r, Txn)
    assert (t.amount_paisa, t.merchant, t.account, t.ts) == (200000, "bKash_AddMoney D", "DBBL-1002", datetime(2026, 8, 21, 14, 19))
    assert one(r, CardState).available_paisa == 941347
    z = run("dbbl_usd0")
    assert not [x for x in z if isinstance(x, Txn)] and one(z, CardState).available_paisa == 6133013
    p = one(run("dbbl_bill"), Txn)
    assert p.kind == "payment" and p.amount_paisa == 200000 and p.merchant == "DPDC"
    assert one(run("dbbl_transfer"), Txn).kind == "transfer"

def test_dhaka_bank():
    c = one(run("dhaka_credit"), Txn)
    assert c.kind == "transfer" and c.amount_paisa == 1500000 and c.balance_paisa == 1913625
    w = one(run("dhaka_withdraw"), Txn)
    assert w.kind == "withdrawal" and w.amount_paisa == 1900000 and w.balance_paisa == 10625

def test_ebl():
    t = one(run("ebl_purchase"), Txn)
    assert (t.amount_paisa, t.account, t.merchant) == (596000, "EBL-1004", "DAILY SHOPPING DESH LO Kh")
    assert t.ts == datetime(2026, 10, 30, 12, 45, 2)
    assert one(run("ebl_purchase"), CardState).available_paisa == 8662419

def test_bkash():
    t = one(run("bkash_pay"), Txn)
    assert (t.amount_paisa, t.ref, t.kind) == (1000, "TRXAAAAAA1", "payment")
    assert t.merchant == "As Sunnah Foundation"
    assert one(run("bkash_pay_of"), Txn).amount_paisa == 120000
    assert run("bkash_fail") == [] and run("bkash_ok_notice") == []
    d = one(run("bkash_loan_due"), Due)
    assert d.due_date == date(2026, 12, 2) and d.amount_paisa == 41295

def test_pathao():
    t = one(run("pathao_paid"), Txn)
    assert t.amount_paisa == 122657 and t.merchant == "Pathao Pay Later"

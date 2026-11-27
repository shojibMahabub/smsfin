from datetime import datetime
from types import SimpleNamespace
from smsfin import db, merge, scheduler
from smsfin._sms_row import SmsRow
from fixtures.sms_samples import S

CFG = SimpleNamespace(schedule={"daily": "21:00", "weekly": "09:00"}, card_limits={"EBL-1004": 30000000}, ebl_due_day=15)

class Gemini:
    def ask(self, p): return "Shopping" if "Merchant" in p else "- Keep an eye on card use."

def rows():
    base = datetime(2026, 8, 20, 10, 0)
    names = ["nrb_purchase", "nrb_bill", "dbbl_purchase", "ebl_purchase", "bkash_pay", "dhaka_withdraw", "nrb_garbled"]
    return [SmsRow(base.replace(day=15 + i), *S[n]) for i, n in enumerate(names)]

def test_e2e_backfill_then_nothing_more():
    conn = db.open(":memory:")
    stats = merge.ingest_sms(conn, rows())
    assert stats.unparsed == 1
    sent = []
    now = datetime(2026, 11, 26, 22, 0)
    n = scheduler.execute(conn, CFG, now, lambda t, f: sent.append((t, f)), Gemini())
    assert n == 1
    text, files = sent[0]
    for section in ("Monthly", "Quarterly", "Yearly", "Today so far"):
        assert section in text
    assert "1 messages could not be parsed" in text
    assert files and files[0][0].endswith(".csv")
    assert scheduler.execute(conn, CFG, now, lambda t, f: sent.append((t, f)), Gemini()) == 0

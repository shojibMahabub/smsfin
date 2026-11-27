from datetime import date, datetime
import io
import pikepdf, pytest
from smsfin import pdf_statements as ps
from smsfin.gmail_source import Pdf
from fixtures import statements as F

def kinds(res): return [(t.kind, t.amount_paisa, t.merchant) for t in res.txns]

def test_parse_dbbl_statement_text():
    r = ps.parse_text("DBBL", F.DBBL, "m1")
    assert r.due.due_date == date(2026, 12, 15) and r.due.amount_paisa == 14989413 and r.due.min_paisa == 749470
    assert r.card.limit_paisa == 20000000 and r.card.available_paisa == 4547637 and r.card.account == "DBBL-1002"
    ks = kinds(r)
    assert len(ks) == 8
    assert ('purchase', 43618, 'PM *Tigo play.google.c HK') in ks   # USD purchase: BDT column used
    assert ('fee', 128399, 'Debit Interest') in ks
    assert ("payment", 200000, "DPDC Pre Paid Meter (10000001)") in ks
    assert ("fee", 2250, "Value Added Tax") in ks
    assert ("purchase", 255543, "CURSOR, AI POWERED IDE CURSOR.COM US") in ks
    assert any(k[0] == "transfer" and k[1] == 1500000 for k in ks)
    assert ("transfer", 500000, "Card payment received") in ks
    assert r.txns[0].ts == datetime(2026, 10, 28) and r.txns[0].source == "pdf"

def test_parse_nrb_statement_text_indian_grouping():
    r = ps.parse_text("NRB", F.NRB, "m2")
    assert r.due.due_date == date(2025, 9, 6) and r.due.amount_paisa == 12608887 and r.due.min_paisa == 1358928
    assert r.card.limit_paisa == 27000000 and r.card.available_paisa == 2888738
    ks = kinds(r)
    assert ("purchase", 43000, "HEAL BD PHARMACY LIMITED Khilgaon TSO") in ks
    assert ("fee", 5000, "DIGITAL TRANSACTION FEE CLICK NRBCLICK") in ks   # settlement amount, not source amount
    assert ("transfer", 1300000, "Card payment received") in ks
    assert any(k[1] == 500000 and "NRBCLICK" in k[2] for k in ks)
    assert len(ks) == 6
    assert ('transfer', 766825, 'Card installment repayment') in ks
    assert ('fee', 198642, 'Charge interest') in ks

def test_parse_dhaka_statement_text():
    r = ps.parse_text("DHAKA", F.DHAKA, "m3")
    assert r.due is None            # account closed: history only
    ks = kinds(r)
    assert ("purchase", 115500, "SHWAPNO-BANASHREE E BL,RAMPURA,DHAKA,BD") in ks
    assert ("transfer", 1000000, "Card payment received") in ks
    assert ("fee", 2000, "IBFT FEE") in ks and ("fee", 281272, "INTEREST CHARGES") in ks
    ibft = [t for t in r.txns if t.merchant == "IBFT FEE"][0]
    assert ibft.ts.date() == date(2025, 12, 19)

def _pdf(password):
    p = pikepdf.new(); p.add_blank_page()
    buf = io.BytesIO()
    if password: p.save(buf, encryption=pikepdf.Encryption(user=password, owner=password))
    else: p.save(buf)
    return buf.getvalue()

def test_decrypt_with_password():
    pdf = Pdf("NRB", "m", "a.pdf", _pdf("9750"), datetime(2026, 1, 1))
    assert ps.open_pdf(pdf, {"NRB": "9750"}) is not None

def test_wrong_password_raises_StatementLocked():
    pdf = Pdf("NRB", "m", "a.pdf", _pdf("9750"), datetime(2026, 1, 1))
    with pytest.raises(ps.StatementLocked):
        ps.open_pdf(pdf, {"NRB": "0000"})

def test_empty_password_means_try_without():
    pdf = Pdf("DBBL", "m", "a.pdf", _pdf(None), datetime(2026, 1, 1))
    assert ps.open_pdf(pdf, {"DBBL": ""}) is not None

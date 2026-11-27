from __future__ import annotations
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional
from .models import CardState, Due, Txn

AMT = r"[\d,]+\.\d\d"

class StatementLocked(Exception):
    pass

@dataclass
class StatementResult:
    txns: list = field(default_factory=list)
    due: Optional[Due] = None
    card: Optional[CardState] = None

def paisa(s: str) -> int:
    whole, _, frac = s.replace(",", "").partition(".")
    return int(whole) * 100 + int((frac + "00")[:2])

def _date(s: str) -> datetime:
    for f in ("%d-%b-%Y", "%d-%b-%y", "%d/%m/%y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s.title(), f)
        except ValueError:
            pass
    raise ValueError(s)

def _find(rx, text, flags=0):
    m = re.search(rx, text, flags)
    return m.group(1) if m else None

def _kind_fee(d: str) -> bool:
    return bool(re.search(r"(?i)\bfee\b|\btax\b|\bvat\b|interest|charge", d))

def _header(account: str, text: str, with_due: bool, ts: datetime):
    limit = _find(rf"(?<!Available )Credit Limit ({AMT})", text)
    avail = _find(rf"Available (?:Credit )?Limit:? ({AMT})", text)
    card = CardState(account, ts, None, paisa(avail) if avail else None, paisa(limit) if limit else None)
    due = None
    if with_due:
        dd = _find(r"Payment Due Date:? ?(\d\d-[A-Za-z]{3}-\d{2,4})", text)
        tot = _find(rf"Total Outstanding ({AMT})", text)
        mn = _find(rf"Minimum Payment(?: Due)? ({AMT})", text)
        if dd and tot:
            due = Due(account, _date(dd).date(), paisa(tot), paisa(mn) if mn else None, "pdf", "statement")
    return card, due

def _parse_dbbl(text, msg_id):
    acct = "DBBL-" + (_find(r"Card Number[^\n]*?(\d{4})\s*$", text, re.M)
                      or _find(r"\d{4}[\d ]*[*Xx]{2,}[*Xx ]*(\d{4})", text)
                      or _find(r"Card (?:No\.?|Number)\D{0,30}?(\d{4})\b", text) or "")
    sd = _find(r"Statement Date (\d\d-[A-Za-z]{3}-\d\d)", text)
    card, due = _header(acct, text, True, _date(sd) if sd else datetime.now())
    txns = []
    rx = re.compile(rf"^(\d\d-[A-Za-z]{{3}}-\d\d) (?:\d{{6}}\*+\d{{4}} )?(.+) (?:BDT|USD) ({AMT}) ({AMT}) ({AMT}) ({AMT})$", re.M)
    for i, m in enumerate(rx.finditer(text)):
        ts, d, dr, cr = _date(m[1]), m[2].strip(), paisa(m[4]), paisa(m[5])
        if cr > 0 and dr == 0:
            kind, merch, amt = "transfer", "Card payment received", cr
        elif d.startswith("Purchase "):
            kind, merch, amt = "purchase", d[len("Purchase "):], dr
        elif d.startswith("NexusPay- Bill Pay to "):
            kind, merch, amt = "payment", d[len("NexusPay- Bill Pay to "):], dr
        elif d.startswith("NexusPay- NPSB to"):
            kind, merch, amt = "transfer", d, dr
        elif _kind_fee(d):
            kind, merch, amt = "fee", d, dr
        else:
            kind, merch, amt = "purchase", d, dr
        txns.append(Txn("pdf", acct, ts, amt, kind, merch, None, None, f"{msg_id}:{i}"))
    return StatementResult(txns, due, card)

def _parse_nrb(text, msg_id):
    acct = "NRB-" + (_find(r"Card No: \d+\*+(\d{4})", text) or "")
    sd = _find(r"Statement Date:? ?(\d\d-[A-Za-z]{3}-\d{4})", text)
    card, due = _header(acct, text, True, _date(sd) if sd else datetime.now())
    txns = []
    rx = re.compile(rf"^(\d\d/\d\d/\d\d) (.+?) (?:BDT )?{AMT}(?:Dr|Cr) BDT -?({AMT})(Dr|Cr) -?{AMT}$", re.M)
    for i, m in enumerate(rx.finditer(text)):
        ts, d, amt, side = _date(m[1]), m[2].strip(), paisa(m[3]), m[4]
        if side == "Cr" or d.startswith("Payment Received"):
            kind, merch = "transfer", "Card payment received"
        elif d.startswith("Installment repayment"):
            kind, merch = "transfer", "Card installment repayment"
        elif d.startswith("Purchase "):
            kind, merch = "purchase", d[len("Purchase "):]
        elif d.startswith("Debit Transfer "):
            kind, merch = "purchase", d[len("Debit Transfer "):]
        elif _kind_fee(d):
            kind, merch = "fee", d
        else:
            kind, merch = "purchase", d
        txns.append(Txn("pdf", acct, ts, amt, kind, merch, None, None, f"{msg_id}:{i}"))
    return StatementResult(txns, due, card)

def _parse_dhaka(text, msg_id):
    acct = "DHAKACARD-" + (_find(r"\d{6}\*+(\d{4})", text) or "")
    txns, last = [], None
    for line in text.splitlines():
        m = re.match(r"^(?:(\d\d-[A-Za-z]{3}-\d{4}) )?(.+)$", line.strip())
        if not m:
            continue
        rest = m[2]
        if m[1]:
            last = _date(m[1])
        if last is None:
            continue
        up = rest.upper()
        if up.startswith("PAYMENT RECEIVED"):
            a = re.search(rf"BDT ({AMT}) CR$", rest)
            kind, merch = "transfer", "Card payment received"
        elif up.startswith("PURCHASE ") or up.startswith("P2P TRANSFER"):
            a = re.match(rf"^(?:PURCHASE |P2P TRANSFER )?(.+?)\s*({AMT}) BDT {AMT}$", rest)
            if not a:
                continue
            kind = "purchase" if up.startswith("PURCHASE ") else "transfer"
            merch = a[1].strip()
            amt = paisa(a[2])
            txns.append(Txn("pdf", acct, last, amt, kind, merch, None, None, f"{msg_id}:{len(txns)}"))
            continue
        elif re.search(r"\bFEE\b|INTEREST|^VAT ON|OVER-LIMIT", up) and re.search(rf"BDT ({AMT})$", rest):
            a = re.search(rf"BDT ({AMT})$", rest)
            kind, merch = "fee", re.sub(rf"\s*BDT {AMT}$", "", rest).strip()
        else:
            continue
        if a:
            amt = paisa(a[1])
            txns.append(Txn("pdf", acct, last, amt, kind, merch, None, None, f"{msg_id}:{len(txns)}"))
    return StatementResult(txns, None, None)

_PARSERS = {"DBBL": _parse_dbbl, "NRB": _parse_nrb, "DHAKA": _parse_dhaka}

def parse_text(bank: str, text: str, msg_id: str) -> StatementResult:
    return _PARSERS[bank](text, msg_id)

def open_pdf(pdf, passwords: dict):
    import pikepdf
    tried = []
    for pw in (passwords.get(pdf.bank, ""), ""):
        if pw in tried:
            continue
        tried.append(pw)
        try:
            return pikepdf.open(io.BytesIO(pdf.data), password=pw)
        except pikepdf.PasswordError:
            continue
    raise StatementLocked(pdf.bank)

def parse_statement(pdf, passwords: dict) -> StatementResult:
    import pdfplumber
    doc = open_pdf(pdf, passwords)
    buf = io.BytesIO()
    doc.save(buf)
    with pdfplumber.open(io.BytesIO(buf.getvalue())) as p:
        text = "\n".join((pg.extract_text() or "") for pg in p.pages)
    return parse_text(pdf.bank, text, pdf.msg_id)

from __future__ import annotations
import re
from datetime import date, datetime
from ._sms_row import SmsRow
from .models import CardState, Due, Txn

NUM = r"(\d[\d ,]*(?:\.\d+)?)"

def paisa(s: str) -> int:
    s = s.replace(" ", "").replace(",", "")
    whole, _, frac = s.partition(".")
    return int(whole) * 100 + int((frac + "00")[:2])

def norm(sender: str) -> str:
    return re.sub(r"[^a-z0-9]", "", sender.lower())

FINANCIAL = {"nrbbank", "16216", "dhakabank", "ebl", "bkash", "pathaopay"}

def is_financial_sender(sender: str) -> bool:
    return norm(sender) in FINANCIAL

def _txn(row, account, ts, amt, kind, merchant, bal=None, ref=None, d=0):
    return Txn("sms", account, ts, amt, kind, merchant.strip(), bal, ref, row.raw_id, d)

def _is_otp(b: str) -> bool:
    return bool(re.search(r"\bOTP\b|one time password|Security Code|Token is|Verification Code", b, re.I))

def _nrb(row, b):
    m = re.search(rf"You have (?:purchased|Mail/Phone Order) BDT {NUM} on (\d\d:\d\d) (\d\d\.\d\d\.\d\d) from (.+?) "
                  rf"using card no\.\S*?(\d{{4}})\. Balance: BDT {NUM}", b)
    if m:
        ts = datetime.strptime(f"{m[3]} {m[2]}", "%d.%m.%y %H:%M")
        acct = f"NRB-{m[5]}"
        return [_txn(row, acct, ts, paisa(m[1]), "purchase", m[4], ref=None),
                CardState(acct, ts, None, paisa(m[6]), None)]
    m = re.search(rf"Your payment of BDT {NUM} of card \S*?(\d{{4}}) received on (\d\d:\d\d) (\d\d\.\d\d\.\d\d)", b)
    if m:
        ts = datetime.strptime(f"{m[4]} {m[3]}", "%d.%m.%y %H:%M")
        return [_txn(row, f"NRB-{m[2]}", ts, paisa(m[1]), "transfer", "Card repayment", d=1)]
    m = re.search(rf"Bill [A-Z]{{3}}-\d\d; Total Due: Tk {NUM}, Min Due: Tk {NUM}; .*?Card# \*+(\d{{4}}); Due Date (\d\d-[A-Z]{{3}}-\d\d)", b)
    if m:
        d = datetime.strptime(m[4].title(), "%d-%b-%y").date()
        return [Due(f"NRB-{m[3]}", d, paisa(m[1]), paisa(m[2]), "sms", "NRB credit card bill")]
    return None

def _dbbl(row, b):
    if re.search(r"is declined for", b):
        return []
    m = re.search(rf"Card#? ?\d+\*+(\d{{4}}) has been debited \((?!Account Transfer)(.+?)\) by BDT {NUM} on (\d\d/\d\d/\d{{4}})", b)
    if m:
        ts = datetime.strptime(m[4], "%d/%m/%Y")
        return [_txn(row, f"DBBL-{m[1]}", ts, paisa(m[3]), "purchase", m[2])]
    m = re.search(rf"for (BDT|USD) {NUM} at (.+?) on (\d\d/\d\d/\d{{4}} \d\d:\d\d)\. Available limit BDT {NUM}", b)
    if m:
        cm = re.search(r"Card#? ?\d+\*+(\d{4})", b)
        acct = f"DBBL-{cm[1]}" if cm else "DBBL"
        ts = datetime.strptime(m[4], "%d/%m/%Y %H:%M")
        out = [CardState(acct, ts, None, paisa(m[5]), None)]
        amt = paisa(m[2])
        if m[1] == "USD" and amt != 0:
            return out  # BDT amount unknown; statement PDF supplies the spend
        if amt != 0:
            out.insert(0, _txn(row, acct, ts, amt, "purchase", m[3]))
        return out
    m = re.search(rf"Tk{NUM} paid to (\S+) Id .*?Date:(\d\d-[A-Z]{{3}}-\d\d \d\d:\d\d:\d\d [ap]m)", b)
    if m:
        ts = datetime.strptime(m[3].title().replace("-", " ", 0), "%d-%b-%y %I:%M:%S %p")
        return [_txn(row, "DBBL", ts, paisa(m[1]), "payment", m[2])]
    m = re.search(rf"Cr\. Card \d+\*+(\d{{4}}) has been debited \(Account Transfer to (.+?)\) by BDT {NUM} on (\d\d/\d\d/\d{{4}})", b)
    if m:
        ts = datetime.strptime(m[4], "%d/%m/%Y")
        return [_txn(row, f"DBBL-{m[1]}", ts, paisa(m[3]), "transfer", m[2], d=-1)]
    return None

def _dhaka(row, b):
    m = re.search(rf"Tk {NUM} has been debited from your AC:\S+ using (.+?) on (\d\d-[A-Za-z]{{3}}-\d{{4}})\. Current balance:Tk {NUM}", b)
    if m:
        ts = datetime.strptime(m[3], "%d-%b-%Y")
        return [_txn(row, "DHAKA", ts, paisa(m[1]), "transfer", m[2], bal=paisa(m[4]), d=-1)]
    m = re.search(rf"Tk {NUM} has been credited to your AC:\S+ as (.+?) on (\d\d-[A-Za-z]{{3}}-\d{{4}})\. Current balance:Tk {NUM}", b)
    if m:
        ts = datetime.strptime(m[3], "%d-%b-%Y")
        kind = "transfer" if "IBFT" in m[2] else "credit"
        return [_txn(row, "DHAKA", ts, paisa(m[1]), kind, m[2], bal=paisa(m[4]))]
    m = re.search(rf"^(\d\d-[A-Za-z]{{3}}-\d\d \d\d:\d\d:\d\d [AP]M)\s+Cash Withdrawal BDT {NUM} at (.+?)\s+Card:.*?Balance: BDT {NUM}", b, re.S)
    if m:
        ts = datetime.strptime(m[1], "%d-%b-%y %I:%M:%S %p")
        return [_txn(row, "DHAKA", ts, paisa(m[2]), "withdrawal", m[3], bal=paisa(m[4]))]
    return None

def _ebl(row, b):
    m = re.search(rf"Purchase txn BDT {NUM} from (.+?)\. Card \d+\*+(\d{{4}}) on (\d\d-[A-Za-z]{{3}}-\d\d \d\d:\d\d:\d\d [AP]M) BST\. Balance: BDT {NUM}", b)
    if m:
        ts = datetime.strptime(m[4], "%d-%b-%y %I:%M:%S %p")
        acct = f"EBL-{m[3]}"
        return [_txn(row, acct, ts, paisa(m[1]), "purchase", m[2]), CardState(acct, ts, None, paisa(m[5]), None)]
    if "Schedule of Charges" in b or "Dear Cardholder" in b:
        return []
    return None

def _bkash(row, b):
    if re.search(r"is being reserved|Cashback|automatically deducted|will be (?:auto|deduct)", b, re.I):
        return []
    m = re.search(rf"received deposit from (.+?) of Tk {NUM} from .*?Balance Tk {NUM}\. TrxID (\w+) at (\d\d/\d\d/\d{{4}} \d\d:\d\d)", b, re.S)
    if m:
        ts = datetime.strptime(m[5], "%d/%m/%Y %H:%M")
        return [_txn(row, "BKASH", ts, paisa(m[2]), "transfer", f"Deposit from {m[1]}", bal=paisa(m[3]), ref=m[4], d=1)]
    m = re.search(rf"Digital Loan Repayment of Tk {NUM} is successful\. Balance Tk {NUM}\. TrxID (\w+) at (\d\d/\d\d/\d{{4}} \d\d:\d\d)", b)
    if m:
        ts = datetime.strptime(m[4], "%d/%m/%Y %H:%M")
        return [_txn(row, "BKASH", ts, paisa(m[1]), "payment", "bKash Digital Loan repayment", bal=paisa(m[2]), ref=m[3])]
    m = re.search(rf"Bill successfully paid\.\s*Biller: (.+?)\s*\n.*?Amount: Tk {NUM}\s*Fee: Tk {NUM}\s*TrxID: (\w+) at (\d\d/\d\d/\d{{4}} \d\d:\d\d)", b, re.S)
    if m:
        ts = datetime.strptime(m[5], "%d/%m/%Y %H:%M")
        return [_txn(row, "BKASH", ts, paisa(m[2]) + paisa(m[3]), "payment", re.sub(r"\s*\(.*?\)", "", m[1]), ref=m[4])]
    m = re.search(rf"Payment (?:of )?Tk ?{NUM} to (.+?) is successful\. Balance Tk {NUM}\. TrxID (\w+) at (\d\d/\d\d/\d{{4}} \d\d:\d\d)", b)
    if m:
        ts = datetime.strptime(m[5], "%d/%m/%Y %H:%M")
        merchant = re.sub(r"-\d*-?RM\d+$", "", m[2]).replace("As Sunnah Foundation-1", "As Sunnah Foundation")
        merchant = re.sub(r"-RM\d+$", "", merchant)
        return [_txn(row, "BKASH", ts, paisa(m[1]), "payment", merchant, bal=paisa(m[3]), ref=m[4])]
    m = re.search(rf"received Loan of Tk {NUM} from (.+?) in your bKash Account\. Your first repayment of TK {NUM} is due on (\d\d/\d\d/\d{{4}})", b)
    if m:
        d = datetime.strptime(m[4], "%d/%m/%Y").date()
        return [Due("BKASH-LOAN", d, paisa(m[3]), None, "sms", f"{m[2]} loan repayment")]
    m = re.search(rf"received Digital Loan Tk {NUM} from (.+?)\. Balance Tk {NUM}\. TrxID (\w+) at (\d\d/\d\d/\d{{4}} \d\d:\d\d)", b)
    if m:
        ts = datetime.strptime(m[5], "%d/%m/%Y %H:%M")
        return [_txn(row, "BKASH", ts, paisa(m[1]), "credit", f"{m[2]} loan", bal=paisa(m[3]), ref=m[4])]
    return None

def _pathao(row, b):
    m = re.search(rf"Paid to (.+?)\.\s+Amount BDT {NUM} Fee BDT {NUM}\s+Balance BDT {NUM}\s+TrxID (\w+)\s+(\d\d:\d\d \d\d/\d\d/\d{{4}})", b)
    if m:
        ts = datetime.strptime(m[6], "%H:%M %d/%m/%Y")
        return [_txn(row, "PATHAO", ts, paisa(m[2]), "payment", m[1], bal=paisa(m[4]), ref=m[5])]
    return None


def _d(fmt, text):
    return datetime.strptime(text.title() if "%b" in fmt else text, fmt)

def _dbbl_x(row, b):
    m = re.search(rf"has been credited \((.+?)\) by BDT {NUM} on (\d\d/\d\d/\d{{4}})", b)
    if m:
        cm = re.search(r"Card#? ?\d+\*+(\d{4})", b)
        return [_txn(row, f"DBBL-{cm[1]}" if cm else "DBBL", _d("%d/%m/%Y", m[3]), paisa(m[2]), "transfer", m[1], d=1)]
    m = re.search(rf"Payment of BDT {NUM} against DBBL Cr\. Card#? ?\d+\*+(\d{{4}}) has been received.*? on (\d\d/\d\d/\d{{4}} \d\d:\d\d)", b)
    if m:
        return [_txn(row, f"DBBL-{m[2]}", _d("%d/%m/%Y %H:%M", m[3]), paisa(m[1]), "transfer", "Card repayment", d=1)]
    m = re.search(rf"Card #?(\d{{4}}) bill for \S+ is ?: ?BDT {NUM} ?, Min Payment: ?BDT {NUM} ?, ?Due date: (\d\d-[A-Za-z]{{3}}-(?:\d{{4}}|\d\d))", b)
    if m:
        return [Due(f"DBBL-{m[1]}", _d("%d-%b-%Y" if len(m[4]) == 11 else "%d-%b-%y", m[4]).date(), paisa(m[2]), paisa(m[3]), "sms", "DBBL credit card bill")]
    if re.search(r"has been CANCELLED|Purchase transaction reversed", b):
        return []
    return None

def _nrb_x(row, b):
    if "Transaction reversed" in b:
        return []
    return None

def _dhaka_x(row, b):
    m = re.search(rf"^(\d\d-[A-Za-z]{{3}}-\d\d \d\d:\d\d:\d\d [AP]M)\s+Purchase BDT {NUM} at (.+?)\s+Card:.*?Balance: BDT {NUM}", b, re.S)
    if m:
        return [_txn(row, "DHAKA", _d("%d-%b-%y %I:%M:%S %p", m[1]), paisa(m[2]), "purchase", m[3], bal=paisa(m[4]))]
    m = re.search(rf"^(\d\d-\d\d-\d\d \d\d:\d\d:\d\d [ap]m)\s+Card Payment BDT {NUM}", b, re.S)
    if m:
        return [_txn(row, "DHAKA", _d("%d-%m-%y %I:%M:%S %p", m[1].upper()), paisa(m[2]), "transfer", "Card payment", d=1)]
    m = re.search(rf"Tk {NUM} has been credited to your AC:\S+ using (.+?) on (\d\d-[A-Za-z]{{3}}-\d{{4}})\. Current balance:Tk {NUM}", b)
    if m:
        return [_txn(row, "DHAKA", _d("%d-%b-%Y", m[3]), paisa(m[1]), "transfer", m[2], bal=paisa(m[4]), d=1)]
    m = re.search(rf"Tk {NUM} has been debited from your A/?C:\S+ (?:as |for )(.+?) on (\d\d-[A-Za-z]{{3}}-\d{{4}})\. Current balance:Tk {NUM}", b)
    if m:
        kind = "fee" if "Fee" in m[2] else "transfer"
        return [_txn(row, "DHAKA", _d("%d-%b-%Y", m[3]), paisa(m[1]), kind, m[2], bal=paisa(m[4]))]
    m = re.search(rf"Tk {NUM} has been deposited to your AC:\S+ as (.+?) on (\d\d-[A-Za-z]{{3}}-\d{{4}})\. Current balance:Tk {NUM}", b)
    if m:
        return [_txn(row, "DHAKA", _d("%d-%b-%Y", m[3]), paisa(m[1]), "credit", m[2], bal=paisa(m[4]))]
    if re.search(r"was declined|the balance of your A/C|statement of .*Total Due|Bill payment of BDT .* to Dhaka Bank Credit Card", b, re.S):
        return []
    return None

def _ebl_x(row, b):
    m = re.search(rf"NPSB Fund Transfer BDT {NUM} using Card \d+\*+(\d{{4}}) on (\d\d-[A-Za-z]{{3}}-\d\d \d\d:\d\d:\d\d [AP]M)", b)
    if m:
        return [_txn(row, f"EBL-{m[2]}", _d("%d-%b-%y %I:%M:%S %p", m[3]), paisa(m[1]), "transfer", "NPSB fund transfer", d=-1)]
    m = re.search(rf"Monthly bill \d+\*+(\d{{4}}) \S+; Total Due: BDT {NUM}, Min Due: BDT {NUM}, Last Pmt: (\d\d-[A-Za-z]{{3}}-\d\d)", b)
    if m:
        return [Due(f"EBL-{m[1]}", _d("%d-%b-%y", m[4]).date(), paisa(m[2]), paisa(m[3]), "sms", "EBL credit card bill")]
    return None

_BK_TAIL = rf"Fee Tk {NUM}\. Balance Tk {NUM}\. TrxID (\w+) at (\d\d/\d\d/\d{{4}} \d\d:\d\d)"

def _bkash_x(row, b):
    m = re.search(rf"received (?:a )?deposit of Tk {NUM} from (.+?)\. {_BK_TAIL}", b)
    if m:
        return [_txn(row, "BKASH", _d("%d/%m/%Y %H:%M", m[6]), paisa(m[1]), "transfer", f"Deposit from {m[2]}", bal=paisa(m[4]), ref=m[5], d=1)]
    m = re.search(rf"received Tk {NUM} from \d+\..*?{_BK_TAIL}", b, re.S)
    if m:
        return [_txn(row, "BKASH", _d("%d/%m/%Y %H:%M", m[5]), paisa(m[1]), "credit", "Received from bKash user", bal=paisa(m[3]), ref=m[4])]
    m = re.search(rf"Cash In Tk {NUM} from \d+ successful\. {_BK_TAIL}", b)
    if m:
        return [_txn(row, "BKASH", _d("%d/%m/%Y %H:%M", m[5]), paisa(m[1]), "transfer", "Cash in", bal=paisa(m[3]), ref=m[4], d=1)]
    m = re.search(rf"Cash Out Tk {NUM} to \d+ successful\. {_BK_TAIL}", b)
    if m:
        return [_txn(row, "BKASH", _d("%d/%m/%Y %H:%M", m[5]), paisa(m[1]) + paisa(m[2]), "withdrawal", "Cash out", bal=paisa(m[3]), ref=m[4])]
    m = re.search(rf"Payment Tk {NUM} to \d+ successful\..*?{_BK_TAIL}", b, re.S)
    if m:
        return [_txn(row, "BKASH", _d("%d/%m/%Y %H:%M", m[5]), paisa(m[1]) + paisa(m[2]), "payment", "bKash payment to user", bal=paisa(m[3]), ref=m[4])]
    m = re.search(rf"Bill Payment of Tk {NUM} for (.+?) is successful\. {_BK_TAIL}", b)
    if m:
        kind = "transfer" if "Credit Card" in m[2] else "payment"
        return [_txn(row, "BKASH", _d("%d/%m/%Y %H:%M", m[6]), paisa(m[1]), kind, f"Bill payment {m[2]}", bal=paisa(m[4]), ref=m[5])]
    m = re.search(rf"Received Recharge request of Tk {NUM} for \d+\. {_BK_TAIL}", b)
    if m:
        return [_txn(row, "BKASH", _d("%d/%m/%Y %H:%M", m[5]), paisa(m[1]) + paisa(m[2]), "payment", "Mobile recharge", bal=paisa(m[3]), ref=m[4])]
    if re.search(r"Recharge request (?:of .* was successful|has failed)|Send Money request|is returned at|is cancelled", b):
        return []
    return None

def _pathao_x(row, b):
    m = re.search(rf"Add money successful from card.*?Amount BDT {NUM} Fee BDT {NUM}\s+Balance BDT {NUM}\s+TrxID (\w+)\s+(\d\d:\d\d \d\d/\d\d/\d{{4}})", b, re.S)
    if m:
        return [_txn(row, "PATHAO", _d("%H:%M %d/%m/%Y", m[5]), paisa(m[1]), "transfer", "Add money", bal=paisa(m[3]), ref=m[4], d=1)]
    m = re.search(rf"Payment successful to (.+?)\.\s+Amount BDT {NUM} Fee BDT {NUM}\s+Balance BDT {NUM}\s+TrxID (\w+)\s+(\d\d:\d\d \d\d/\d\d/\d{{4}})", b, re.S)
    if m:
        return [_txn(row, "PATHAO", _d("%H:%M %d/%m/%Y", m[6]), paisa(m[2]), "payment", m[1], bal=paisa(m[4]), ref=m[5])]
    return None

def _chain(*fns):
    def run(row, b):
        for f in fns:
            r = f(row, b)
            if r is not None:
                return r
        return None
    return run

_PARSERS = {"nrbbank": _chain(_nrb, _nrb_x), "16216": _chain(_dbbl, _dbbl_x), "dhakabank": _chain(_dhaka, _dhaka_x),
            "ebl": _chain(_ebl, _ebl_x), "bkash": _chain(_bkash, _bkash_x), "pathaopay": _chain(_pathao, _pathao_x)}

_BN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

def parse_sms(row: SmsRow):
    """[] = deliberately ignored; None = financial-looking but unparsed."""
    s = norm(row.sender)
    if s not in FINANCIAL:
        return []
    b = row.body.translate(_BN)  # Bangla digits -> ASCII so amounts and dates parse
    if _is_otp(b):
        return []
    res = _PARSERS[s](row, b)
    if res is not None:
        return res
    if re.search(r"\b(BDT|Tk)\b ?\d|Tk\d", b):
        return None
    return []

from datetime import datetime
from smsfin._sms_row import SmsRow
from smsfin.sms_parsers import parse_sms

def p(sender, body):
    return parse_sms(SmsRow(datetime(2026, 1, 1), sender, body))

def test_bkash_loan_repayment():
    r = p("bKash", "Your Digital Loan Repayment of Tk 1,760.55 is successful. Balance Tk 8,239.45. TrxID TRXAAAAAA3 at 02/06/2026 10:38.")
    assert r[0].amount_paisa == 176055 and r[0].kind == "payment"

def test_dhaka_card_purchase():
    r = p("DHAKA BANK", "13-Nov-25 01:32:23 PM\nPurchase BDT 1,710.00 at TURFA FOODS Dhaka BANGLADESH\nCard: 444444***1005\nBalance: BDT 8,366.39\nHelpline: 16474")
    assert r[0].amount_paisa == 171000 and r[0].kind == "purchase"

def test_ebl_monthly_bill_is_due():
    r = p("EBL", "Monthly bill 433333******1004 SEP2026; Total Due: BDT 17521.11, Min Due: BDT 525.63, Last Pmt: 20-SEP-26. Statement link https://x")
    assert r[0].account == "EBL-1004" and r[0].min_paisa == 52563

def test_declined_ignored_and_card_repayment_is_transfer():
    assert p("16216", "Your DBBL Cr. Card# 4**1002 is declined for BDT 420.00. Reason: Insufficient balance. Available limit BDT 160.65.Helpline 16216") == []
    r = p("NRB Bank", "Your payment of BDT 180 000.00 of card 400000******1001 received on 10:33 02.06.26 which will be available at your card within next working day. Helpline: 16568")
    assert r[0].kind == "transfer" and r[0].amount_paisa == 18000000


def test_bangla_digits_are_read():
    from datetime import datetime
    from smsfin._sms_row import SmsRow
    from smsfin.sms_parsers import parse_sms
    body = "Dear Client, Tk ২৫০০০ has been debited from your AC:120*****09999 using Dhaka Bank GO on ১১-Nov-২০২৬. Current balance:Tk ৫৬০৯.২৫ Helpline:16474"
    t = parse_sms(SmsRow(datetime(2026, 11, 11, 15, 17), "DHAKA BANK", body))[0]
    assert t.amount_paisa == 2500000 and t.direction == -1 and t.balance_paisa == 560925


def test_sheet_timestamps_with_and_without_space_before_ampm():
    from datetime import datetime
    from smsfin.sheets_source import parse_timestamp
    assert parse_timestamp("May 24, 2025 at 01:23 PM") == datetime(2025, 5, 24, 13, 23)
    assert parse_timestamp("June 03, 2025 at 10:49 AM") == datetime(2025, 6, 3, 10, 49)
    assert parse_timestamp("May 13, 2026 at 12:55PM") == datetime(2026, 5, 13, 12, 55)
    assert parse_timestamp("May 13, 2026 at 12:00AM") == datetime(2026, 5, 13, 0, 0)

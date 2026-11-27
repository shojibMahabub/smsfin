from datetime import date
from smsfin import analytics as an, render, analyst
from smsfin.models import Due

def summ():
    s = an.Summary(an.Period("daily", date(2026, 8, 1), date(2026, 8, 1)))
    s.spend_by_category = {"Food": 150000}
    s.top_merchants = [("DOMINOS", 150000)]
    s.outflow, s.inflow = 150000, 0
    s.card_status = [an.CardStatus("NRB-1001", None, 2500000, 10000000, 75.0)]
    s.upcoming_dues = [Due("NRB-1001", date(2026, 9, 6), 21857717, 2138038, "sms", "bill")]
    s.ledger_rows = [{"account": "NRB-1001", "ts": "2026-08-01T12:00:00", "amount": 150000, "kind": "purchase",
                      "merchant": "DOMINOS", "category": "Food", "balance": None}]
    s.unparsed_count = 3
    return s

class G:
    def __init__(self, fail=False): self.fail, self.prompts = fail, []
    def ask(self, p):
        self.prompts.append(p)
        if self.fail: raise RuntimeError("down")
        return "Spending looks fine."

def test_report_without_narrative_still_renders():
    t = render.report_text(summ(), None)
    assert "Tk 1,500.00" in t and "DOMINOS" in t and "06 Sep 2026" in t and "3 messages could not be parsed" in t
    assert "Spending looks fine" not in t

def test_prompt_has_no_card_numbers_or_raw_sms():
    g = G()
    assert analyst.narrate(summ(), g) == "Spending looks fine."
    assert "9750" not in g.prompts[0] and "NRB" in g.prompts[0]

def test_narrate_returns_none_on_error():
    assert analyst.narrate(summ(), G(fail=True)) is None
    assert analyst.narrate(summ(), None) is None

def test_ledger_csv():
    b = render.ledger_csv(summ()).decode()
    assert b.splitlines()[0].startswith("account,ts") and "DOMINOS" in b


def test_ledger_csv_direction():
    s = summ()
    s.ledger_rows = [{"account": "DBBL-1002", "ts": "2026-11-19T00:00:00", "amount": 845500, "kind": "transfer",
                      "merchant": "Card payment received", "category": "", "balance": None, "direction": 1},
                     {"account": "DHAKA", "ts": "2026-11-11T00:00:00", "amount": 2500000, "kind": "transfer",
                      "merchant": "Dhaka Bank GO", "category": "", "balance": None, "direction": -1}]
    rows = render.ledger_csv(s).decode().splitlines()
    assert rows[1].split(",")[5:8] == ["in", "8455.0", "8455.0"]
    assert rows[2].split(",")[5:8] == ["out", "25000.0", "-25000.0"]

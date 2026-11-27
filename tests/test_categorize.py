from smsfin import categorize, db

class FakeGemini:
    def __init__(self, answer="Shopping", fail=False):
        self.calls, self.answer, self.fail, self.prompts = 0, answer, fail, []
    def ask(self, prompt):
        self.calls += 1; self.prompts.append(prompt)
        if self.fail: raise RuntimeError("down")
        return self.answer

def test_rule_hit_no_gemini_call():
    conn, g = db.open(":memory:"), FakeGemini()
    assert categorize.categorize(conn, "DOMINOS PIZZA", g) == "Food"
    assert g.calls == 0

def test_unknown_calls_gemini_once_then_cached():
    conn, g = db.open(":memory:"), FakeGemini("Shopping")
    assert categorize.categorize(conn, "XYZ MART 9981", g) == "Shopping"
    assert categorize.categorize(conn, "XYZ MART 9981", g) == "Shopping"
    assert g.calls == 1

def test_gemini_failure_returns_Other():
    conn = db.open(":memory:")
    assert categorize.categorize(conn, "QQQ", FakeGemini(fail=True)) == "Other"

def test_invalid_gemini_answer_returns_Other():
    conn = db.open(":memory:")
    assert categorize.categorize(conn, "QQQ2", FakeGemini("banana")) == "Other"

def test_prompt_contains_only_merchant_name():
    import re
    conn, g = db.open(":memory:"), FakeGemini()
    categorize.categorize(conn, "SOME SHOP 123456789", g)
    assert not re.search(r"\d{6,}", g.prompts[0])

def test_no_gemini_means_Other():
    assert categorize.categorize(db.open(":memory:"), "unknown thing", None) == "Other"

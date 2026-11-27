from datetime import date
from smsfin import analyst
from test_render import summ, G

def test_briefing_uses_ai_voice_and_prompt_has_persona_and_alerts():
    g = G()
    t = analyst.briefing(summ(), g, alerts=["⚠️ Food budget 90% used"])
    assert t.startswith("Spending looks fine.")
    p = g.prompts[0]
    assert "employee" in p and "boss" in p.lower() and "Food budget 90% used" in p
    assert "9750" not in p

def test_briefing_fallback_is_first_person_not_a_report():
    t = analyst.briefing(summ(), None, alerts=["⏰ no SMS since 19 Nov"])
    assert t.startswith("Good") or t.startswith("Hi")
    assert "Tk 1,500.00" in t and "DOMINOS" in t and "06 Sep 2026" in t
    assert "I " in t and "📊" not in t and "By category" not in t
    assert "no SMS since 19 Nov" in t and "3 messages" in t

def test_briefing_fallback_on_ai_error():
    t = analyst.briefing(summ(), G(fail=True))
    assert "Tk 1,500.00" in t

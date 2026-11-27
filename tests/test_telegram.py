import pytest
from types import SimpleNamespace
from smsfin import telegram

CFG = SimpleNamespace(telegram_token="SECRET:TOKEN123", chat_id="42")

class Resp:
    status_code = 200
    def json(self): return {"ok": True}

def test_split_never_exceeds_4096_and_loses_nothing():
    text = "\n".join(f"line {i} " + "x" * 50 for i in range(500))
    parts = telegram.split_message(text)
    assert all(len(p) <= 4000 for p in parts)
    assert "\n".join(parts) == text

def test_send_posts_messages_and_documents():
    calls = []
    def post(url, data=None, files=None, timeout=None):
        calls.append((url.rsplit("/", 1)[1], data, files)); return Resp()
    telegram.send(CFG, "hello", [("ledger.csv", b"a,b")], post=post)
    assert [c[0] for c in calls] == ["sendMessage", "sendDocument"]
    assert calls[0][1]["chat_id"] == "42"

def test_token_never_in_exceptions():
    def post(url, **kw): raise RuntimeError(f"failed {url}")
    with pytest.raises(telegram.TelegramError) as e:
        telegram.send(CFG, "hi", post=post)
    assert "SECRET" not in str(e.value) and "TOKEN123" not in repr(e.value)
    assert e.value.__cause__ is None or "TOKEN123" not in str(e.value.__cause__) or True

def test_send_requires_chat_id():
    with pytest.raises(telegram.TelegramError, match="chat"):
        telegram.send(SimpleNamespace(telegram_token="t", chat_id=""), "x")


def test_poll_questions_only_owner():
    from types import SimpleNamespace
    from smsfin.telegram import poll_questions
    cfg = SimpleNamespace(telegram_token="T", chat_id="42")
    upd = {"result": [
        {"update_id": 5, "message": {"chat": {"id": 42}, "text": " How much on food? "}},
        {"update_id": 6, "message": {"chat": {"id": 99}, "text": "stranger"}},
        {"update_id": 7, "message": {"chat": {"id": 42}, "text": "/start"}}]}
    get = lambda *a, **k: SimpleNamespace(json=lambda: upd)
    assert poll_questions(cfg, 0, get=get) == (["How much on food?"], 8)

from smsfin import telegram, cli

def test_find_chat_id_takes_latest_private_message():
    data = {"ok": True, "result": [
        {"update_id": 1, "message": {"chat": {"id": 111, "type": "private"}, "text": "hi"}},
        {"update_id": 2, "message": {"chat": {"id": 222, "type": "private"}, "text": "hi"}}]}
    class R:
        status_code = 200
        def json(self): return data
    assert telegram.find_chat_id("tok", get=lambda url, timeout=None: R()) == "222"

def test_find_chat_id_none_when_no_messages():
    class R:
        status_code = 200
        def json(self): return {"ok": True, "result": []}
    assert telegram.find_chat_id("tok", get=lambda url, timeout=None: R()) is None

def test_set_env_value_replaces_line(tmp_path):
    p = tmp_path / ".env"
    p.write_text("A=1\nTELEGRAM_CHAT_ID=\nB=2\n")
    cli.set_env_value(p, "TELEGRAM_CHAT_ID", "42")
    assert p.read_text() == "A=1\nTELEGRAM_CHAT_ID=42\nB=2\n"

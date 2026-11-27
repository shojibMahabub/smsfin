import os, sqlite3
from datetime import date, datetime
from pathlib import Path
import pytest
from smsfin import db, lock, telegram, health, log as logmod

class R:
    def __init__(self, code, body=None): self.status_code, self._b = code, body or {}
    def json(self): return self._b

class Cfg:
    chat_id, telegram_token = "1", "SECRETTOKEN"
    def __init__(self, root=None): self.root = root

def test_lock_blocks_second_holder_and_releases(tmp_path):
    f = tmp_path / "x.lock"
    with lock.single_instance(f):
        with pytest.raises(lock.Busy):
            with lock.single_instance(f): pass
    with lock.single_instance(f): pass

def test_stale_lock_is_reclaimed(tmp_path):
    f = tmp_path / "x.lock"; f.write_text("1")
    os.utime(f, (1, 1))
    with lock.single_instance(f): pass

def test_telegram_retries_5xx_then_succeeds():
    seq = [R(502), R(429, {"parameters": {"retry_after": 1}}), R(200)]
    calls, sleeps = [], []
    def post(url, **kw): calls.append(url); return seq.pop(0)
    telegram.send(Cfg(), "hi", post=post, sleep=sleeps.append)
    assert len(calls) == 3 and len(sleeps) == 2

def test_telegram_gives_up_with_clean_error_and_no_token():
    def post(url, **kw): raise ConnectionError(url)
    with pytest.raises(telegram.TelegramError) as e:
        telegram.send(Cfg(), "hi", post=post, sleep=lambda s: None)
    assert "SECRETTOKEN" not in str(e.value)

def test_db_uses_wal(tmp_path):
    c = db.open(tmp_path / "a.db")
    assert c.execute("pragma journal_mode").fetchone()[0] == "wal"

def test_log_file_rotates_config(tmp_path):
    lg = logmod.setup(tmp_path, console=False)
    lg.info("hello")
    for h in lg.handlers: h.flush()
    assert "hello" in (tmp_path / "logs" / "smsfin.log").read_text()

def test_health_reports_missing_and_fresh_heartbeat(tmp_path):
    c = db.open(tmp_path / "a.db")
    cfg = Cfg(tmp_path); cfg.gemini_key = ""
    msgs = dict((m, l) for l, m in health.check(c, cfg, date.today()))
    assert any("No successful scheduled run" in m for m in msgs)
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "last_ok.txt").write_text(datetime.now().isoformat())
    assert any("Scheduled run is healthy" in m for _, m in health.check(c, cfg, date.today()))
    assert any("integrity is fine" in m for _, m in health.check(c, cfg, date.today()))

from smsfin import config

def _root(tmp_path, toml):
    (tmp_path / ".env").write_text("TELEGRAM_BOT_TOKEN=x\n")
    (tmp_path / "settings.toml").write_text(toml)
    return tmp_path

def test_bad_settings_give_friendly_errors(tmp_path):
    for toml in ["[schedule]\ndaily = '9pm'", "[ebl]\ndue_day = 40", "[budgets]\nFood = 'lots'", "oops ="]:
        with pytest.raises(config.ConfigError):
            config.load(_root(tmp_path, toml))

def test_good_settings_load(tmp_path):
    c = config.load(_root(tmp_path, "[schedule]\ndaily='21:30'\n[ebl]\ndue_day=15\n[budgets]\nFood=5000"))
    assert c.schedule["daily"] == "21:30" and c.budgets["Food"] == 500000

def test_serve_helpers_exist_and_port_probe_runs(tmp_path):
    from smsfin import server
    server._write_pid(tmp_path)
    assert (tmp_path / "logs" / "serve.pid").read_text() == str(os.getpid())
    server._replace_previous(tmp_path)  # must not kill the test process when the port is free

import sqlite3
from datetime import date, datetime
from types import SimpleNamespace
from smsfin import backup, db, health
from smsfin.models import Txn

def test_backup_once_a_day_and_prune(tmp_path):
    p = tmp_path / "smsfin.db"
    c = db.open(p); db.upsert_txn(c, Txn("sms", "A", datetime(2026, 11, 1), 100, "purchase", "X", None, None, "1")); c.close()
    assert backup.backup(p, date(2026, 11, 1)).exists()
    assert backup.backup(p, date(2026, 11, 1)) is None
    for d in range(2, 20):
        backup.backup(p, date(2026, 11, d), keep=5)
    files = sorted((tmp_path / "backups").glob("*.db"))
    assert len(files) == 5 and files[-1].name == "smsfin-2026-11-19.db"
    assert sqlite3.connect(str(files[-1])).execute("select count(*) from txn").fetchone()[0] == 1
    assert backup.last_backup(p) == date(2026, 11, 19)

def test_health_flags_stale_feed_and_missing_backup(tmp_path):
    c = db.open(tmp_path / "smsfin.db")
    db.upsert_txn(c, Txn("sms", "A", datetime(2026, 11, 19, 10), 100, "purchase", "X", None, None, "1"))
    cfg = SimpleNamespace(root=tmp_path, telegram_token="t", chat_id="1", gemini_key="")
    res = dict((t, l) for l, t in health.check(c, cfg, date(2026, 11, 27)))
    assert any("No new SMS for 8 days" in t for t in res)
    assert any(t.startswith("No recent backup") for t in res)
    assert res["Gemini key missing: no AI categories or Q&A"] == "warn"
    assert res["Telegram is connected"] == "ok"

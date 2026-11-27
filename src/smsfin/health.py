"""Plain-language self-check: what is working, what needs the owner's attention."""
from __future__ import annotations
from datetime import date, datetime
from . import backup

def check(conn, cfg, today: date) -> list[tuple[str, str]]:
    """[(level, message)] with level 'ok' | 'warn' | 'bad'."""
    out = []
    tok, chat, gem = (getattr(cfg, k, "") for k in ("telegram_token", "chat_id", "gemini_key"))
    n = conn.execute("select count(*) from txn").fetchone()[0]
    out.append(("ok" if n else "bad", f"{n} transactions stored" if n else "No transactions yet"))
    last = conn.execute("select max(ts) from txn where source='sms'").fetchone()[0]
    if last:
        days = (today - datetime.fromisoformat(last).date()).days
        out.append(("ok", "SMS feed is current") if days <= 3 else
                   ("bad", f"No new SMS for {days} days (last: {last[:10]}). Check the IFTTT applet on your phone."))
    else:
        out.append(("bad", "No SMS received yet"))
    unparsed = conn.execute("select count(*) from unparsed").fetchone()[0]
    out.append(("ok", "Every bank SMS was understood") if not unparsed else
               ("warn", f"{unparsed} bank messages could not be read"))
    b = backup.last_backup(cfg.root / "smsfin.db")
    out.append(("ok", f"Backup is current ({b})") if b and (today - b).days <= 2 else
               ("warn", "No recent backup of your data" if not b else f"Last backup was {(today - b).days} days ago"))
    out.append(("ok" if tok and chat else "bad",
                "Telegram is connected" if tok and chat else "Telegram is not connected"))
    out.append(("ok" if gem else "warn",
                "Gemini analyst key found" if gem else "Gemini key missing: no AI categories or Q&A"))
    f = cfg.root / "logs" / "last_ok.txt"
    try:
        age = datetime.now() - datetime.fromisoformat(f.read_text().strip())
        out.append(("ok", "Scheduled run is healthy") if age.total_seconds() < 36 * 3600 else
                   ("bad", f"The last successful run was {age.days} days ago. Is the Task Scheduler job installed and the PC on?"))
    except (OSError, ValueError):
        out.append(("warn", "No successful scheduled run recorded yet (install the Task Scheduler job)"))
    try:
        ok = conn.execute("pragma quick_check").fetchone()[0] == "ok"
    except Exception:
        ok = False
    out.append(("ok", "Database integrity is fine") if ok else ("bad", "Database failed its integrity check - restore from backups/"))
    due = conn.execute("select count(*) from due where due_date >= ?", (today.isoformat(),)).fetchone()[0]
    out.append(("ok" if due else "warn", f"{due} upcoming due date(s) known" if due else "No upcoming card due dates known"))
    return out

from __future__ import annotations
import argparse
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from . import config, db, lock, log as logmod, merge, scheduler, telegram

def now_dhaka() -> datetime:
    return datetime.now(ZoneInfo("Asia/Dhaka")).replace(tzinfo=None)

def set_env_value(path: Path, key: str, value: str) -> None:
    lines, done = [], False
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith(key + "="):
            line, done = f"{key}={value}", True
        lines.append(line)
    if not done:
        lines.append(f"{key}={value}")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")

def _gemini(cfg):
    if not cfg.gemini_key:
        return None
    from .gemini import GeminiClient
    return GeminiClient(cfg.gemini_key)

def refresh_data(conn, cfg) -> merge.IngestStats:
    from . import google_auth, sheets_source
    creds = google_auth.credentials(cfg.root)
    drive, sheets, gmail = google_auth.services(creds)
    stats = merge.ingest_sms(conn, sheets_source.fetch_sms(drive, sheets))
    try:
        from . import gmail_source, pdf_statements
        for pdf in gmail_source.fetch_statement_pdfs(gmail, conn):
            try:
                res = pdf_statements.parse_statement(pdf, cfg.pdf_passwords)
            except pdf_statements.StatementLocked as e:
                logmod.get().warning("statement locked (%s); check PDF_PASS_* in .env", e)
                continue
            merge.apply_pdf_txns(conn, res.txns)
            for item in (res.due, res.card):
                if item is not None:
                    merge._store(conn, item)
            conn.execute("insert or ignore into processed_pdf values (?)", (pdf.msg_id,))
            conn.commit()
    except ImportError:
        pass
    return stats

def answer_pending(conn, cfg, gem, wait: int = 0) -> int:
    """Answer questions the owner sent to the bot; returns how many were answered."""
    from . import chat
    f = cfg.root / "tg_offset.txt"
    off = int(f.read_text().strip() or 0) if f.exists() else 0
    qs, nxt = telegram.poll_questions(cfg, off, wait=wait)
    for q in qs:
        reply = chat.answer(conn, q, now_dhaka().date(), gem.ask) if gem else "Gemini key missing in .env"
        telegram.send(cfg, reply)
    if nxt != off:
        f.write_text(str(nxt))
    return len(qs)

def _main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="smsfin")
    ap.add_argument("cmd", choices=["run", "backfill", "auth", "init-chat", "listen", "dashboard", "serve", "backup", "doctor"])
    ap.add_argument("--dry-run", action="store_true", help="print instead of sending")
    ap.add_argument("--root", default=".")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    cfg = config.load(root)
    logmod.setup(root, console=a.cmd not in ("dashboard",))
    if a.cmd == "auth":
        from . import google_auth
        google_auth.credentials(root)
        print("Google sign-in saved.")
        return 0
    if a.cmd == "init-chat":
        cid = telegram.find_chat_id(cfg.telegram_token)
        if not cid:
            print("No message found. Send any message to your bot in Telegram, then run again.")
            return 1
        set_env_value(root / ".env", "TELEGRAM_CHAT_ID", cid)
        cfg.chat_id = cid
        telegram.send(cfg, "smsfin connected ✅")
        print("Chat connected.")
        return 0
    if a.cmd == "serve":
        from . import server
        server.serve(cfg, refresh_data, now_dhaka)
        return 0
    conn = db.open(root / "smsfin.db")
    if a.cmd in ("backup", "doctor"):
        from . import backup, health
        made = backup.backup(root / "smsfin.db", now_dhaka().date()) if a.cmd == "backup" else None
        if a.cmd == "backup":
            print(f"backup saved: {made}" if made else "today's backup already exists")
        else:
            for lvl, msg in health.check(conn, cfg, now_dhaka().date()):
                print({"ok": "[ OK ]", "warn": "[WARN]", "bad": "[FIX ]"}[lvl], msg)
        return 0
    stats = refresh_data(conn, cfg)
    try:
        from . import backup
        backup.backup(root / "smsfin.db", now_dhaka().date())
    except Exception as e:
        logmod.get().warning("backup failed: %s", type(e).__name__)
    print(f"ingested: {stats.new_txns} new transactions, {stats.unparsed} unparsed")
    gem = _gemini(cfg)
    if a.cmd == "dashboard":
        from . import dashboard
        now = now_dhaka()
        data = dashboard.build_data(conn, now.date(), now, limits=cfg.card_limits, budgets=cfg.budgets,
                                    extra_dues=scheduler._extra_dues(cfg, now.date()))
        out = root / "dashboard.html"
        out.write_text(dashboard.render_html(data), encoding="utf-8")
        print(f"wrote {out}")
        return 0
    if a.cmd == "listen":
        import time
        print("Listening for questions on Telegram. Close this window to stop.")
        while True:
            try:
                answer_pending(conn, cfg, gem, wait=25)
            except Exception as e:
                logmod.get().warning("listen error: %s", type(e).__name__)
                time.sleep(10)
    if a.dry_run:
        text, _ = scheduler.backfill_text(conn, cfg, now_dhaka(), gem)
        print(text)
        return 0
    if a.cmd == "backfill":
        conn.execute("delete from report_log")
        conn.commit()
    n = scheduler.execute(conn, cfg, now_dhaka(), lambda t, f: telegram.send(cfg, t, f), gem)
    print(f"sent {n} report(s)")
    mark_ok(root)
    try:
        k = answer_pending(conn, cfg, gem)
        if k:
            print(f"answered {k} question(s)")
    except Exception as e:
        logmod.get().warning("question check failed: %s", type(e).__name__)
    return 0

def mark_ok(root: Path) -> None:
    d = root / "logs"
    d.mkdir(exist_ok=True)
    (d / "last_ok.txt").write_text(now_dhaka().isoformat(), encoding="utf-8")

def main(argv=None) -> int:
    """Exit codes: 0 ok (or another run already active), 1 unexpected failure, 2 configuration problem."""
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        root = Path(argv[argv.index("--root") + 1] if "--root" in argv else ".").resolve()
        if argv and argv[0] in ("run", "backfill") and "--dry-run" not in argv:
            with lock.single_instance(root / "smsfin.lock"):
                return _main(argv)
        return _main(argv)
    except lock.Busy:
        logmod.get().info("another run is in progress; skipping")
        return 0
    except config.ConfigError as e:
        print(f"Configuration problem: {e}", file=sys.stderr)
        return 2
    except SystemExit:
        raise
    except Exception:
        logmod.get().exception("smsfin failed")
        print("smsfin failed - details are in logs/smsfin.log", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())

"""Local live dashboard: `python -m smsfin serve` -> http://localhost:8765 (127.0.0.1 only)."""
from __future__ import annotations
import os
import json
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from . import dashboard, db

WEB = Path(__file__).with_name("web")
PORT = 8765
REFRESH_EVERY = 30 * 60


def build_payload(conn, today, now, limits=None, budgets=None, extra_dues=None) -> dict:
    d = dashboard.build_data(conn, today, now, limits=limits, budgets=budgets, extra_dues=extra_dues)
    d["txns"] = dashboard.all_txns(conn)
    d["accounts"] = sorted({t["account"] for t in d["txns"]})
    d["categories"] = sorted({t["category"] for t in d["txns"] if t["type"] == "spend"})
    from .categorize import CATEGORIES
    d["all_categories"] = sorted(set(CATEGORIES) | {t["cat_now"] for t in d["txns"] if t.get("cat_now")})
    return d


def page_html() -> str:
    funcs = "\n".join((WEB / n).read_text(encoding="utf-8") for n in ("filters.js", "ui.js"))
    return (WEB / "app.html").read_text(encoding="utf-8").replace("/*FUNCS*/", funcs)


class State:
    def __init__(self, cfg, refresh, now_fn):
        self.cfg, self.refresh_fn, self.now_fn = cfg, refresh, now_fn
        self.lock = threading.Lock()
        self.status = "ready"

    def payload(self) -> dict:
        from . import scheduler
        conn = db.open(self.cfg.root / "smsfin.db")
        try:
            now = self.now_fn()
            d = build_payload(conn, now.date(), now, limits=self.cfg.card_limits, budgets=self.cfg.budgets,
                              extra_dues=scheduler._extra_dues(self.cfg, now.date()))
            from . import health
            d["health"] = [{"level": l, "text": t} for l, t in health.check(conn, self.cfg, now.date())]
            d["status"] = self.status
            return d
        finally:
            conn.close()

    def set_category(self, body: dict) -> dict:
        from . import categorize
        scope, cat = body.get("scope"), (body.get("category") or "").strip()
        merchant = body.get("merchant")
        if scope not in ("txn", "amount", "merchant") or not isinstance(merchant, str) or len(cat) > 30 \
                or any(ord(c) < 32 for c in cat):
            return {"ok": False, "error": "bad request"}
        ts, amt = body.get("raw_ts"), body.get("paisa")
        if not (isinstance(ts, str) or ts is None) or not (isinstance(amt, int) or amt is None):
            return {"ok": False, "error": "bad request"}
        conn = db.open(self.cfg.root / "smsfin.db")
        try:
            if not conn.execute("select 1 from txn where merchant=? limit 1", (merchant,)).fetchone():
                return {"ok": False, "error": "unknown merchant"}
            categorize.set_override(conn, scope, merchant, ts, amt, cat or None)
        finally:
            conn.close()
        return {"ok": True}

    def refresh(self) -> str:
        if not self.lock.acquire(blocking=False):
            return "already refreshing"
        try:
            self.status = "refreshing…"
            conn = db.open(self.cfg.root / "smsfin.db")
            try:
                st = self.refresh_fn(conn, self.cfg)
                try:
                    from . import backup
                    backup.backup(self.cfg.root / "smsfin.db", self.now_fn().date())
                except Exception:
                    pass
                self.status = f"updated {self.now_fn():%H:%M} · {st.new_txns} new"
            finally:
                conn.close()
        except Exception as e:  # keep serving old data
            self.status = f"refresh failed ({type(e).__name__})"
        finally:
            self.lock.release()
        return self.status


def make_handler(state: State):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _ok_host(self) -> bool:
            return (self.headers.get("Host") or "") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

        def _send(self, code, body: bytes, ctype="application/json; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self._ok_host():
                return self._send(403, b"{}")
            if self.path in ("/", "/index.html"):
                return self._send(200, page_html().encode("utf-8"), "text/html; charset=utf-8")
            if self.path.startswith("/api/data"):
                return self._send(200, json.dumps(state.payload(), ensure_ascii=False).encode("utf-8"))
            self._send(404, b"{}")

        def do_POST(self):
            origin = self.headers.get("Origin")
            if not self._ok_host() or (origin and origin not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}")):
                return self._send(403, b"{}")
            if self.path == "/api/refresh":
                return self._send(200, json.dumps({"status": state.refresh()}).encode("utf-8"))
            if self.path == "/api/category":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
                except (ValueError, UnicodeDecodeError):
                    return self._send(400, b"{}")
                res = state.set_category(body if isinstance(body, dict) else {})
                return self._send(200 if res["ok"] else 400, json.dumps(res).encode("utf-8"))
            self._send(404, b"{}")
    return H


def _pidfile(root):
    return root / "logs" / "serve.pid"

def _write_pid(root) -> None:
    _pidfile(root).parent.mkdir(exist_ok=True)
    _pidfile(root).write_text(str(os.getpid()))

def _port_busy() -> bool:
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0

def _replace_previous(root) -> None:
    """Starting the dashboard again replaces the old instance (no separate restart step)."""
    import signal
    import time
    f = _pidfile(root)
    if _port_busy() and f.exists():
        try:
            os.kill(int(f.read_text().strip()), signal.SIGTERM)
        except (OSError, ValueError):
            pass
        for _ in range(20):
            if not _port_busy():
                break
            time.sleep(0.25)

def serve(cfg, refresh, now_fn) -> None:
    state = State(cfg, refresh, now_fn)

    def loop():
        while True:
            time.sleep(REFRESH_EVERY)
            state.refresh()
    threading.Thread(target=loop, daemon=True).start()
    threading.Thread(target=state.refresh, daemon=True).start()
    _replace_previous(cfg.root)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(state))
    _write_pid(cfg.root)
    print(f"SMS Fin dashboard: http://localhost:{PORT}  (refreshes every 30 min; Ctrl+C or close window to stop)")
    srv.serve_forever()

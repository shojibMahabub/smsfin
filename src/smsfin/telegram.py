from __future__ import annotations
import time
import requests

LIMIT = 4000

class TelegramError(Exception):
    pass

def split_message(text: str) -> list:
    chunks = []
    for line in text.split("\n"):
        chunks += [line[i:i + LIMIT] for i in range(0, len(line), LIMIT)] or [""]
    parts, cur = [], None
    for ch in chunks:
        if cur is None:
            cur = ch
        elif len(cur) + 1 + len(ch) > LIMIT:
            parts.append(cur)
            cur = ch
        else:
            cur += "\n" + ch
    parts.append(cur if cur is not None else "")
    return parts

def _retrying(post, sleep=time.sleep, tries: int = 4):
    """Wrap post: retry network errors, HTTP 429 and 5xx with backoff (honours Telegram retry_after)."""
    def call(url, **kw):
        for i in range(tries):
            try:
                r = post(url, **kw)
            except Exception:
                if i == tries - 1:
                    raise
                sleep(2 ** i)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                if i == tries - 1:
                    return r
                wait = 2 ** i
                try:
                    wait = max(wait, int(r.json().get("parameters", {}).get("retry_after", 0)))
                except Exception:
                    pass
                sleep(min(wait, 60))
                continue
            return r
    return call

def send(cfg, text: str, files=(), post=requests.post, sleep=time.sleep):
    post = _retrying(post, sleep)
    if not cfg.chat_id:
        raise TelegramError("chat id not set; run init-chat first")
    base = f"https://api.telegram.org/bot{cfg.telegram_token}/"
    try:
        for part in split_message(text):
            r = post(base + "sendMessage", data={"chat_id": cfg.chat_id, "text": part}, timeout=30)
            if r.status_code != 200:
                raise TelegramError(f"telegram sendMessage failed (HTTP {r.status_code})")
        for name, data in files:
            r = post(base + "sendDocument", data={"chat_id": cfg.chat_id},
                     files={"document": (name, data)}, timeout=60)
            if r.status_code != 200:
                raise TelegramError(f"telegram sendDocument failed (HTTP {r.status_code})")
    except TelegramError:
        raise
    except Exception as e:  # never leak the token-bearing URL
        raise TelegramError(f"telegram request failed ({type(e).__name__})") from None

def find_chat_id(token: str, get=requests.get):
    try:
        r = get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=30)
        res = r.json().get("result", [])
    except Exception as e:
        raise TelegramError(f"telegram getUpdates failed ({type(e).__name__})") from None
    for u in reversed(res):
        chat = (u.get("message") or {}).get("chat") or {}
        if chat.get("type") == "private" and "id" in chat:
            return str(chat["id"])
    return None

def poll_questions(cfg, offset: int, get=requests.get, wait: int = 0):
    """Return ([question texts from the owner's chat], next_offset). Other chats are ignored."""
    try:
        r = get(f"https://api.telegram.org/bot{cfg.telegram_token}/getUpdates",
                params={"offset": offset, "timeout": wait}, timeout=wait + 30)
        res = r.json().get("result", [])
    except Exception as e:
        raise TelegramError(f"telegram getUpdates failed ({type(e).__name__})") from None
    out, nxt = [], offset
    for u in res:
        nxt = max(nxt, u["update_id"] + 1)
        msg = u.get("message") or {}
        text = (msg.get("text") or "").strip()
        if str((msg.get("chat") or {}).get("id", "")) == str(cfg.chat_id) and text and not text.startswith("/start"):
            out.append(text)
    return out, nxt

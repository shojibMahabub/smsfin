from __future__ import annotations
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

class ConfigError(Exception):
    pass

@dataclass
class Config:
    root: Path
    telegram_token: str
    chat_id: str
    gemini_key: str
    pdf_passwords: dict = field(default_factory=dict)
    ebl_due_day: int | None = None
    card_limits: dict = field(default_factory=dict)
    budgets: dict = field(default_factory=dict)  # category -> paisa (settings.toml [budgets] is in Tk)
    schedule: dict = field(default_factory=lambda: {"daily": "21:00", "weekly": "09:00"})
    tz: str = "Asia/Dhaka"

def _read_env(path: Path) -> dict:
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out

def _budgets(d: dict) -> dict:
    try:
        return {k: int(float(v) * 100) for k, v in d.items()}
    except (TypeError, ValueError):
        raise ConfigError("settings.toml [budgets] values must be numbers (Tk)") from None

def load(root) -> Config:
    root = Path(root)
    env = _read_env(root / ".env")
    if not env.get("TELEGRAM_BOT_TOKEN"):
        raise ConfigError("TELEGRAM_BOT_TOKEN missing in .env")
    sp = root / "settings.toml"
    try:
        s = tomllib.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"settings.toml is not valid TOML: {e}") from None
    for hh in ("daily", "weekly"):
        v = s.get("schedule", {}).get(hh)
        if v is not None and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(v)):
            raise ConfigError(f"settings.toml [schedule] {hh} must look like 21:00, got {v!r}")
    day = s.get("ebl", {}).get("due_day")
    if day is not None and not (isinstance(day, int) and 1 <= day <= 31):
        raise ConfigError("settings.toml [ebl] due_day must be a day of month (1-31)")
    pw = {k[len("PDF_PASS_"):]: v for k, v in env.items() if k.startswith("PDF_PASS_")}
    return Config(root=root, telegram_token=env["TELEGRAM_BOT_TOKEN"],
                  chat_id=env.get("TELEGRAM_CHAT_ID", ""), gemini_key=env.get("GEMINI_API_KEY", ""),
                  pdf_passwords=pw, ebl_due_day=s.get("ebl", {}).get("due_day"),
                  card_limits=s.get("card_limits", {}),
                  budgets=_budgets(s.get("budgets", {})),
                  schedule={**{"daily": "21:00", "weekly": "09:00"}, **s.get("schedule", {})})

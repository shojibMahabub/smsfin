"""File logging with rotation (logs/smsfin.log). Safe under pythonw (no console)."""
from __future__ import annotations
import logging
import sys
from logging.handlers import RotatingFileHandler

NAME = "smsfin"

def setup(root, level=logging.INFO, console: bool = True) -> logging.Logger:
    lg = logging.getLogger(NAME)
    lg.setLevel(level)
    for h in list(lg.handlers):
        lg.removeHandler(h)
        h.close()
    d = root / "logs"
    d.mkdir(exist_ok=True)
    fh = RotatingFileHandler(d / "smsfin.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    lg.addHandler(fh)
    if console and sys.stderr is not None:
        ch = logging.StreamHandler(sys.stderr)
        ch.setFormatter(logging.Formatter("%(message)s"))
        lg.addHandler(ch)
    lg.propagate = False
    return lg

def get() -> logging.Logger:
    return logging.getLogger(NAME)

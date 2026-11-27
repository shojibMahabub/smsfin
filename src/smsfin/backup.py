"""Daily safety copy of smsfin.db (uses SQLite's own backup API, safe while the dashboard is open)."""
from __future__ import annotations
import sqlite3
from datetime import date
from pathlib import Path

def backup(db_path, today: date, keep: int = 14) -> Path | None:
    """One copy per day in <root>/backups/. Returns the new file, or None if today's copy already exists."""
    db_path = Path(db_path)
    dest_dir = db_path.parent / "backups"
    dest_dir.mkdir(exist_ok=True)
    dest = dest_dir / f"smsfin-{today.isoformat()}.db"
    if dest.exists():
        return None
    src, dst = sqlite3.connect(str(db_path)), sqlite3.connect(str(dest))
    try:
        src.backup(dst)
    finally:
        dst.close(); src.close()
    for old in sorted(dest_dir.glob("smsfin-*.db"))[:-keep]:
        old.unlink()
    return dest

def last_backup(db_path) -> date | None:
    files = sorted((Path(db_path).parent / "backups").glob("smsfin-*.db"))
    try:
        return date.fromisoformat(files[-1].stem[len("smsfin-"):]) if files else None
    except ValueError:
        return None

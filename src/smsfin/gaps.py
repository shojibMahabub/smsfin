from __future__ import annotations
import sqlite3
from datetime import datetime, date, timedelta

def find_gaps(conn, today: date, min_gap_days: int = 7, stale_days: int = 3) -> list[str]:
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT strftime('%Y-%m-%d', ts) FROM txn WHERE source = 'sms' ORDER BY 1")
    rows = cursor.fetchall()
    
    if not rows:
        return []
    
    txn_dates = [datetime.fromisoformat(r[0]).date() for r in rows]
    
    gaps = []
    prev_date = txn_dates[0]
    
    for curr_date in txn_dates[1:]:
        diff = curr_date - prev_date
        if diff.days > min_gap_days:
            n = diff.days - 1
            start_gap = prev_date + timedelta(days=1)
            end_gap = curr_date - timedelta(days=1)
            gaps.append(f"🕳️ No SMS data {start_gap:%d %b %Y} – {end_gap:%d %b %Y} ({n} days) – check IFTTT uploads")
        prev_date = curr_date
    
    latest_date = txn_dates[-1]
    if (today - latest_date).days > stale_days:
        gaps.append(f"⏰ No SMS received since {latest_date:%d %b %Y} – check the IFTTT applet")
        
    return gaps

from __future__ import annotations
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from . import db
from .models import CardState, Due, Txn, effective_direction
from .sms_parsers import parse_sms

@dataclass
class IngestStats:
    new_txns: int = 0
    unparsed: int = 0

def _norm(m: str) -> str:
    return re.sub(r"[^a-z0-9]", "", m.lower())

def _merchant_close(a: str, b: str) -> bool:
    """Same merchant despite truncation, spacing or punctuation ('NexusPay-Top up' ~ 'NexusPay- TopUp to 0184...')."""
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return False
    return a in b or b in a or (len(a) >= 8 and len(b) >= 8 and a[:8] == b[:8])

def same_txn(a: Txn, b: Txn) -> bool:
    if not (a.account == b.account and a.amount_paisa == b.amount_paisa and abs(a.ts - b.ts) <= timedelta(days=1)):
        return False
    if effective_direction(a.kind, a.merchant, a.direction) != effective_direction(b.kind, b.merchant, b.direction):
        return False  # a refund (credit) is never a duplicate of the purchase (debit)
    if _merchant_close(a.merchant, b.merchant):
        return True
    # a transfer is named differently by SMS and statement ("NexusPay- Bill Pay" credit vs "Card payment received")
    return a.kind == b.kind == "transfer"

def _store(conn, item) -> bool:
    if isinstance(item, Txn):
        return db.upsert_txn(conn, item)
    if isinstance(item, Due):
        conn.execute("insert or replace into due values (?,?,?,?,?,?)",
                     (item.account, item.due_date.isoformat(), item.amount_paisa, item.min_paisa, item.source, item.note))
    elif isinstance(item, CardState):
        conn.execute("insert or replace into card_state values (?,?,?,?,?)",
                     (item.account, item.ts.isoformat(), item.balance_paisa, item.available_paisa, item.limit_paisa))
    conn.commit()
    return False

def drop_sms_duplicated_by_pdf(conn) -> int:
    """Statement rows win: delete any SMS row that a PDF row already covers (idempotent; order-independent)."""
    n = 0
    for prow in conn.execute("select * from txn where source='pdf'").fetchall():
        p = _load(prow)
        for row in conn.execute("select * from txn where source='sms' and account=? and amount_paisa=?",
                                (p.account, p.amount_paisa)).fetchall():
            old = _load(row)
            if same_txn(old, p):
                conn.execute("insert or ignore into txn_sms values (?,?)", (p.raw_id, old.raw_id))
                conn.execute("delete from txn where source='sms' and account=? and ts=? and amount_paisa=? "
                             "and merchant=? and raw_id=?",
                             (old.account, old.ts.isoformat(), old.amount_paisa, old.merchant, old.raw_id))
                n += 1
    conn.commit()
    return n

def drop_duplicate_notifications(conn) -> int:
    """Banks often send the same event twice. Same account + amount + day + resulting balance = one event.
    Keep a non-transfer row (credit/purchase/...) over a transfer row, otherwise the earliest."""
    n = 0
    groups = conn.execute("select account, substr(ts,1,10), amount_paisa, balance_paisa from txn "
                          "where source='sms' and balance_paisa is not null "
                          "group by 1,2,3,4 having count(*) > 1").fetchall()
    for acct, day, amt, bal in groups:
        rows = conn.execute("select ts, kind, merchant, raw_id from txn where source='sms' and account=? "
                            "and substr(ts,1,10)=? and amount_paisa=? and balance_paisa=? order by ts, raw_id",
                            (acct, day, amt, bal)).fetchall()
        rows.sort(key=lambda r: r[1] == "transfer")  # stable: non-transfer first, then by ts
        for ts, kind, merchant, rid in rows[1:]:
            conn.execute("delete from txn where source='sms' and raw_id=? and account=? and amount_paisa=?",
                         (rid, acct, amt))
            n += 1
    # purchase SMS without a balance: same merchant + amount within 2 minutes is one event
    rows = conn.execute("select account, ts, amount_paisa, merchant, raw_id from txn where source='sms' and kind='purchase' "
                        "and balance_paisa is null order by account, amount_paisa, merchant, ts").fetchall()
    prev = None
    for acct, ts, amt, m, rid in rows:
        t = datetime.fromisoformat(ts)
        if prev and prev[:3] == (acct, amt, m) and (t - prev[3]).total_seconds() <= 120:
            conn.execute("delete from txn where source='sms' and raw_id=? and account=? and amount_paisa=?", (rid, acct, amt))
            n += 1
            continue
        prev = (acct, amt, m, t)
    conn.commit()
    return n

def ingest_sms(conn, rows) -> IngestStats:
    stats = IngestStats()
    for r in rows:
        res = parse_sms(r)
        if res != []:  # keep the original text of anything that became data (never OTPs/promos, which parse to [])
            conn.execute("insert or ignore into sms_raw values (?,?,?,?)", (r.raw_id, r.ts.isoformat(), r.sender, r.body))
        if res is None:
            conn.execute("insert or ignore into unparsed values (?,?,?)", (r.raw_id, r.sender, r.body))
            conn.commit()
            stats.unparsed += 1
            continue
        for item in res:
            if _store(conn, item):
                stats.new_txns += 1
    backfill_direction(conn)
    drop_sms_duplicated_by_pdf(conn)
    drop_duplicate_notifications(conn)
    return stats

def backfill_direction(conn) -> int:
    """Rows stored before direction existed have 0: re-read their saved SMS text to learn in/out."""
    if not conn.execute("select 1 from txn where source='sms' and direction=0 and kind='transfer' limit 1").fetchone():
        return 0
    from ._sms_row import SmsRow
    n = 0
    for rid, ts, sender, body in conn.execute("select raw_id, ts, sender, body from sms_raw").fetchall():
        for t in parse_sms(SmsRow(datetime.fromisoformat(ts), sender, body)) or []:
            if isinstance(t, Txn) and t.direction:
                n += conn.execute("update txn set direction=? where source='sms' and raw_id=? and amount_paisa=? and direction=0",
                                  (t.direction, rid, t.amount_paisa)).rowcount
    conn.commit()
    return n

def _load(row) -> Txn:
    src, acct, ts, amt, kind, m, bal, ref, rid = row[:9]
    return Txn(src, acct, datetime.fromisoformat(ts), amt, kind, m, bal, ref, rid, (row[9] if len(row) > 9 else 0) or 0)

def apply_pdf_txns(conn, txns) -> int:
    n = 0
    for t in txns:
        for row in conn.execute("select * from txn where source='sms' and account=? and amount_paisa=?",
                                (t.account, t.amount_paisa)).fetchall():
            old = _load(row)
            if same_txn(old, t):
                conn.execute("insert or ignore into txn_sms values (?,?)", (t.raw_id, old.raw_id))
                conn.execute("delete from txn where source='sms' and account=? and ts=? and amount_paisa=? "
                             "and merchant=? and raw_id=?",
                             (old.account, old.ts.isoformat(), old.amount_paisa, old.merchant, old.raw_id))
        if db.upsert_txn(conn, t):
            n += 1
    conn.commit()
    return n

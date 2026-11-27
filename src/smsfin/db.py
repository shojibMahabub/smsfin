from __future__ import annotations
import sqlite3
from datetime import datetime
from .models import Txn

SCHEMA = """
create table if not exists txn(source text, account text, ts text, amount_paisa integer, kind text,
  merchant text, balance_paisa integer, ref text, raw_id text,
  unique(account, ts, amount_paisa, merchant, raw_id));
create table if not exists due(account text, due_date text, amount_paisa integer, min_paisa integer,
  source text, note text, unique(account, due_date, source));
create table if not exists card_state(account text, ts text, balance_paisa integer,
  available_paisa integer, limit_paisa integer, unique(account, ts));
create table if not exists merchant_cat(merchant text primary key, category text);
create table if not exists cat_override(key text primary key, category text not null);
create index if not exists idx_txn_ts on txn(ts);
create index if not exists idx_txn_acct_amt on txn(account, amount_paisa);
create index if not exists idx_txn_merchant on txn(merchant);
create table if not exists report_log(kind text, period_start text, period_end text, sent_at text,
  unique(kind, period_start, period_end));
create table if not exists unparsed(raw_id text primary key, sender text, body text);
create table if not exists processed_pdf(msg_id text primary key);
create table if not exists txn_sms(txn_raw_id text, sms_raw_id text, primary key(txn_raw_id, sms_raw_id));
create table if not exists sms_raw(raw_id text primary key, ts text, sender text, body text);
"""

def open(path) -> sqlite3.Connection:  # noqa: A001
    conn = sqlite3.connect(str(path), timeout=15)
    conn.execute("pragma busy_timeout=15000")
    try:
        conn.execute("pragma journal_mode=wal")
    except sqlite3.DatabaseError:
        pass
    conn.executescript(SCHEMA)
    if "direction" not in [r[1] for r in conn.execute("pragma table_info(txn)")]:
        conn.execute("alter table txn add column direction integer default 0")
    return conn

def upsert_txn(conn, t: Txn) -> bool:
    cur = conn.execute(
        "insert or ignore into txn(source,account,ts,amount_paisa,kind,merchant,balance_paisa,ref,raw_id,direction) values (?,?,?,?,?,?,?,?,?,?)",
        (t.source, t.account, t.ts.isoformat(), t.amount_paisa, t.kind, t.merchant,
         t.balance_paisa, t.ref, t.raw_id, t.direction))
    conn.commit()
    return cur.rowcount == 1

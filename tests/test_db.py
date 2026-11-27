from datetime import datetime
from smsfin import db
from smsfin.models import Txn

def mk(**kw):
    d = dict(source="sms", account="NRB-1001", ts=datetime(2026, 8, 15, 19, 20), amount_paisa=520000,
             kind="purchase", merchant="NRBCLICK", balance_paisa=4393220, ref=None, raw_id="s1:2")
    d.update(kw); return Txn(**d)

def test_upsert_txn_idempotent():
    conn = db.open(":memory:")
    assert db.upsert_txn(conn, mk()) is True
    assert db.upsert_txn(conn, mk()) is False

def test_amounts_are_ints():
    conn = db.open(":memory:")
    db.upsert_txn(conn, mk())
    (v,) = conn.execute("select amount_paisa from txn").fetchone()
    assert isinstance(v, int) and v == 520000

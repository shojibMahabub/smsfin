import http.client, json, threading
from datetime import datetime
from types import SimpleNamespace
from http.server import ThreadingHTTPServer
from smsfin import db, server

def test_api_and_host_guard(tmp_path, monkeypatch):
    c = db.open(tmp_path / "smsfin.db")
    c.execute("insert into txn(source,account,ts,amount_paisa,kind,merchant,balance_paisa,ref,raw_id) values('sms','A','2026-11-05T10:00:00',150000,'purchase','TURFA FOODS',null,null,'1')")
    c.execute("update txn set raw_id='r1'"); c.execute("insert into sms_raw values('r1','2026-11-05T10:00:00','EBL','Purchase txn BDT 1,500')")
    c.commit(); c.close()
    cfg = SimpleNamespace(root=tmp_path, card_limits={}, budgets={}, ebl_due_day=None)
    calls = []
    st = server.State(cfg, lambda conn, cfg: calls.append(1) or SimpleNamespace(new_txns=2), lambda: datetime(2026, 11, 27, 1, 0))
    monkeypatch.setattr(server, "PORT", 8799)
    srv = ThreadingHTTPServer(("127.0.0.1", 8799), server.make_handler(st))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def req(method, path, host="127.0.0.1:8799", **h):
            x = http.client.HTTPConnection("127.0.0.1", 8799); x.request(method, path, headers={"Host": host, **h}); r = x.getresponse(); return r.status, r.read()
        s, b = req("GET", "/api/data")
        d = json.loads(b); assert d["txns"][0]["sms"]["body"] == "Purchase txn BDT 1,500"
        assert s == 200 and d["txns"][0]["type"] == "spend" and d["categories"] == ["Food"]
        assert req("GET", "/api/data", host="evil.com")[0] == 403
        assert req("POST", "/api/refresh", Origin="http://evil.com")[0] == 403
        s, b = req("POST", "/api/refresh"); assert s == 200 and calls == [1]
        body = json.dumps({"scope": "merchant", "category": "Donation", "merchant": "TURFA FOODS"})
        x = http.client.HTTPConnection("127.0.0.1", 8799)
        x.request("POST", "/api/category", body=body, headers={"Host": "127.0.0.1:8799", "Origin": "http://evil.com"})
        assert x.getresponse().status == 403
        x = http.client.HTTPConnection("127.0.0.1", 8799)
        x.request("POST", "/api/category", body=body, headers={"Host": "127.0.0.1:8799"}); assert x.getresponse().status == 200
        x = http.client.HTTPConnection("127.0.0.1", 8799)
        x.request("POST", "/api/category", body=body.replace("TURFA FOODS", "NOPE"), headers={"Host": "127.0.0.1:8799"}); assert x.getresponse().status == 400
        d = json.loads(req("GET", "/api/data")[1]); assert d["txns"][0]["category"] == "Donation" and "Donation" in d["all_categories"]
        s, b = req("GET", "/"); assert s == 200 and b"applyFilters" in b and b"/*FUNCS*/" not in b
    finally:
        srv.shutdown()

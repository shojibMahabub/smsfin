import base64
from smsfin import gmail_source as gs, db

class _E:
    def __init__(self, v): self.v = v
    def execute(self): return self.v

class FakeGmail:
    def users(self): return self
    def messages(self): return self
    def attachments(self): return self
    def list(self, userId, q, pageToken=None):
        return _E({"messages": [{"id": "m1"}, {"id": "m2"}]})
    def get(self, userId, id, messageId=None, format=None):
        if messageId:  # attachments().get
            return _E({"data": base64.urlsafe_b64encode(b"%PDF-fake").decode()})
        sender = "no-reply@dutchbanglabank.com" if id == "m1" else "cardstatementinfo@mynrbbank.com"
        return _E({"id": id, "internalDate": "1790000000000", "payload": {
            "headers": [{"name": "From", "value": sender}],
            "parts": [{"filename": "s.pdf", "body": {"attachmentId": "att" + id}}]}})

def test_fetch_statement_pdfs_skips_processed_and_maps_banks():
    conn = db.open(":memory:")
    conn.execute("insert into processed_pdf values ('m2')")
    pdfs = gs.fetch_statement_pdfs(FakeGmail(), conn)
    assert [(p.msg_id, p.bank, p.data) for p in pdfs] == [("m1", "DBBL", b"%PDF-fake")]

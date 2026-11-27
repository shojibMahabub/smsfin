from datetime import datetime
from smsfin import sheets_source as ss

def test_parse_timestamp():
    assert ss.parse_timestamp("May 13, 2026 at 12:55PM") == datetime(2026, 5, 13, 12, 55)
    assert ss.parse_timestamp("August 22, 2026 at 12:45AM") == datetime(2026, 8, 22, 0, 45)

class _Exec:
    def __init__(self, v): self.v = v
    def execute(self): return self.v

class FakeDrive:
    def __init__(self, sheets): self.sheets = sheets
    def files(self): return self
    def list(self, q, fields="", pageSize=100, **kw):
        if "mimeType = 'application/vnd.google-apps.folder'" in q:
            return _Exec({"files": [{"id": "folder1", "name": "SMS"}]})
        return _Exec({"files": [{"id": s, "name": "SMS received"} for s in self.sheets]})

class FakeSheets:
    def __init__(self, data): self.data = data
    def spreadsheets(self): return self
    def values(self): return self
    def get(self, spreadsheetId, range): return _Exec({"values": self.data[spreadsheetId]})

ROW = ["May 13, 2026 at 12:55PM", "bKash", "", "Payment Tk 10.00 to X is successful.", "phone"]

def test_dedupe_across_sheets():
    rows = ss.fetch_sms(FakeDrive(["a", "b"]), FakeSheets({"a": [ROW], "b": [ROW]}))
    assert len(rows) == 1 and rows[0].sender == "bKash"

def test_new_sheet_discovered():
    other = ["May 14, 2026 at 01:00PM", "bKash", "", "x", "phone"]
    data = {"a": [ROW], "b": [other], "c": [["May 15, 2026 at 01:00PM", "Robi", "", "y", "p"]]}
    assert len(ss.fetch_sms(FakeDrive(["a", "b"]), FakeSheets(data))) == 2
    assert len(ss.fetch_sms(FakeDrive(["a", "b", "c"]), FakeSheets(data))) == 3

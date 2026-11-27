from __future__ import annotations
import re
import sys
from datetime import datetime
from ._sms_row import SmsRow

FOLDER_NAME = "SMS"
SHEET_PREFIX = "SMS received"

def parse_timestamp(s: str) -> datetime:
    """'May 13, 2026 at 12:55PM' -> naive datetime (Asia/Dhaka local time)."""
    t = re.sub(r"\s+", " ", s.strip().replace(" at ", " ")).replace("\u202f", " ")
    t = re.sub(r"(\d) ?([AaPp][Mm])$", lambda m: m[1] + m[2].upper(), t)  # '01:23 PM' and '09:52AM' both occur
    return datetime.strptime(t, "%B %d, %Y %I:%M%p")

def _sheet_ids(drive) -> list:
    folders = drive.files().list(
        q=f"name = '{FOLDER_NAME}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false",
        fields="files(id,name)").execute().get("files", [])
    ids = []
    for f in folders:
        res = drive.files().list(
            q=(f"'{f['id']}' in parents and name contains '{SHEET_PREFIX}' and trashed = false "
               "and mimeType = 'application/vnd.google-apps.spreadsheet'"),
            fields="files(id,name)", pageSize=100).execute()
        ids += [x["id"] for x in res.get("files", [])]
    return ids

def fetch_sms(drive, sheets) -> list:
    seen, out = set(), []
    for sid in _sheet_ids(drive):
        vals = sheets.spreadsheets().values().get(spreadsheetId=sid, range="A:E").execute().get("values", [])
        for i, r in enumerate(vals, start=1):
            if len(r) < 4 or not r[0].strip():
                continue
            try:
                ts = parse_timestamp(r[0])
            except ValueError:
                if r[0].strip().lower() != "date":  # the header row is expected
                    print(f"[sheet row {i}: unreadable date {r[0]!r}, skipped]", file=sys.stderr)
                continue
            row = SmsRow(ts, r[1], r[3], sid, i)
            if row.raw_id in seen:
                continue
            seen.add(row.raw_id)
            out.append(row)
    return out

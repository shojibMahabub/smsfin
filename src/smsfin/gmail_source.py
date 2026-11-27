from __future__ import annotations
import base64
from dataclasses import dataclass
from datetime import datetime

SENDERS = {
    "no-reply@dutchbanglabank.com": "DBBL",
    "cardstatementinfo@mynrbbank.com": "NRB",
    "noreplycards@dhakabank.com.bd": "DHAKA",
}

@dataclass
class Pdf:
    bank: str
    msg_id: str
    filename: str
    data: bytes
    received: datetime

def _pdf_parts(part):
    if part.get("filename", "").lower().endswith(".pdf") and part.get("body", {}).get("attachmentId"):
        yield part
    for sub in part.get("parts", []) or []:
        yield from _pdf_parts(sub)

def fetch_statement_pdfs(gmail, conn) -> list:
    q = "has:attachment filename:pdf (" + " OR ".join(f"from:{s}" for s in SENDERS) + ")"
    done = {r[0] for r in conn.execute("select msg_id from processed_pdf")}
    out, token = [], None
    while True:
        res = gmail.users().messages().list(userId="me", q=q, pageToken=token).execute()
        for m in res.get("messages", []):
            if m["id"] in done:
                continue
            msg = gmail.users().messages().get(userId="me", id=m["id"], format="full").execute()
            sender = next((h["value"] for h in msg["payload"]["headers"] if h["name"].lower() == "from"), "")
            bank = next((b for s, b in SENDERS.items() if s in sender.lower()), None)
            if not bank:
                continue
            for part in _pdf_parts(msg["payload"]):
                att = gmail.users().messages().attachments().get(
                    userId="me", messageId=m["id"], id=part["body"]["attachmentId"]).execute()
                out.append(Pdf(bank, m["id"], part["filename"], base64.urlsafe_b64decode(att["data"]),
                               datetime.fromtimestamp(int(msg.get("internalDate", "0")) / 1000)))
                break
        token = res.get("nextPageToken")
        if not token:
            return out

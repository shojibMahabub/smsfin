from __future__ import annotations
import hashlib
from dataclasses import dataclass
from datetime import datetime

@dataclass(frozen=True)
class SmsRow:
    ts: datetime
    sender: str
    body: str
    sheet_id: str = ""
    row: int = 0

    @property
    def raw_id(self) -> str:
        return hashlib.sha1(f"{self.ts.isoformat()}|{self.sender}|{self.body}".encode()).hexdigest()[:16]

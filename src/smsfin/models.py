from __future__ import annotations
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Optional

Kind = Literal["purchase", "credit", "withdrawal", "transfer", "payment", "fee"]

@dataclass(frozen=True)
class Txn:
    source: Literal["sms", "pdf"]
    account: str
    ts: datetime
    amount_paisa: int
    kind: Kind
    merchant: str
    balance_paisa: Optional[int]
    ref: Optional[str]
    raw_id: str
    direction: int = 0  # +1 money in, -1 money out, 0 unknown

@dataclass(frozen=True)
class Due:
    account: str
    due_date: date
    amount_paisa: Optional[int]
    min_paisa: Optional[int]
    source: str
    note: str = ""

@dataclass(frozen=True)
class CardState:
    account: str
    ts: datetime
    balance_paisa: Optional[int]
    available_paisa: Optional[int]
    limit_paisa: Optional[int]

_IN = __import__("re").compile(r"received|repayment|deposit|cash in|add money|credited|card payment$", __import__("re").I)

def effective_direction(kind: str, merchant: str, direction: int = 0) -> int:
    """+1 incoming, -1 outgoing. Stored direction wins; older rows fall back to the wording."""
    if direction:
        return direction
    if kind == "credit":
        return 1
    if kind == "transfer" and _IN.search(merchant or ""):
        return 1
    return -1

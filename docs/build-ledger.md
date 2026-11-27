# SDD ledger — plan: docs/superpowers/plans/2026-11-26-smsfin.md (plan lives in chat workspace; native execution)
Pre-flight: models.py is shared by all tasks; Txn/Due/CardState fixed in Task 1.
Ruling: runtime is Python 3.10 in VM, user's Windows may be 3.11+; config uses tomli fallback — costs nothing if wrong.
Task 1: complete
Task 2: complete (tests/test_sheets_source.py 3 passed)
Task 3: complete (tests/test_sms_parsers.py 8 passed)
Ruling: all datetimes are naive Asia/Dhaka local time — avoids tz mixing between SMS text, sheet timestamps and PDFs; cost: breaks if PC clock tz differs (scheduler must use Asia/Dhaka explicitly).
Ruling: execution order 1,2,3,6,7,8,9,4,5,10 — PDF layouts (Task 4) are riskiest and need real statements; pure-logic tasks first.
Ruling: card "Balance" in NRB/EBL SMS decreases with purchases => stored as available_paisa, not balance.
Ruling: DBBL "bKash_AddMoney", NRBCLICK, NexusPay purchases categorized "Transfers" (card->wallet/bank cash advance) so wallet spending is not double counted.
Task 6: complete (categorize 6 passed)
Task 7: complete (analytics 5 passed; suite 27/27)
Task 8: complete (render/analyst/telegram 8 passed; suite 35/35)
Task 5: complete (merge 5 passed; PDF hookup pending Task 4)
Task 9: complete (scheduler 5, cli 3; suite 48)
Task 4: complete (pdf_statements+gmail_source 7 passed; validated on 3 real statements: 25/25, 19/19, 12/12 lines)
Task 10: complete (e2e 1 passed; suite 56/56)
Ruling: catch-up caps (daily 7, weekly 4, monthly 3, quarterly 2, yearly 1) — avoids message floods after long PC-off; cost: older missed reports skipped.
Ruling: card repayments / installment repayments / payment-received = kind transfer (excluded from spend and income).
Ruling: USD purchases appear only via statements (SMS USD>0 stays unparsed).
Final review: self-review (no subagent used)

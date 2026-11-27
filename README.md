# smsfin

Your personal financial analyst. It merges bank SMS (phone → IFTTT → Google Sheets) with bank-statement PDFs (Gmail) into one local SQLite database, then:

- sends a short analyst-style briefing to Telegram (daily, weekly, monthly, quarterly, yearly) with the full ledger CSV attached,
- answers your questions in the same Telegram chat,
- serves a local dashboard at http://localhost:8765 where you can recategorise any transaction.

All data stays on this PC (`smsfin.db`, daily backups in `backups/`). Only aggregated figures are sent to Gemini; card numbers and raw SMS text are never sent.

## Install (Windows, Python 3.10+)
1. `pip install -e .`
2. Create `.env` next to this file: `TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`, and `PDF_PASS_NRB` / `PDF_PASS_DHAKA` (leave blank if none). `TELEGRAM_CHAT_ID` is filled in by step 5.
3. Google: create a *Desktop app* OAuth client, enable the Gmail, Sheets and Drive APIs, save it as `credentials.json`, then choose menu option 8.
4. Send any message to your bot in Telegram.
5. `python -m smsfin init-chat`
6. Run `smsfin.bat` (menu): option 3 previews the report, option 4 sends it (first run = full history).
7. In the menu choose 7. It installs the hourly Task Scheduler job, which has no console window and catches up after the PC sleeps. `scripts\uninstall_task.ps1` removes it.

## Everyday use
| What | How |
|---|---|
| Everything below | `smsfin.bat` menu, or `python -m smsfin <doctor\|serve\|listen\|backup\|run>` |
| Logs | `logs/smsfin.log` (rotating, 5 × 1 MB) |

## Configuration
- `settings.toml` is validated at startup and gives a plain error if wrong: `[schedule] daily = "21:00"`, `[ebl] due_day = 15`, `[card_limits]` (paisa), `[budgets]` (Tk per category).
- `merchants.toml` holds category rules; categories can also be changed per transaction in the dashboard.

## Operations notes
- One run at a time: a lock file prevents overlapping scheduled runs from sending duplicates; a stale lock expires after 2 hours.
- Telegram sends retry on network errors, 429 and 5xx; a failed report is retried on the next run (nothing is marked sent until it was).
- Exit codes: 0 ok, 1 unexpected failure (see the log), 2 configuration problem.
- Secrets (`.env`, `credentials.json`, `token.json`) and data (`smsfin.db`, `backups/`, `logs/`) are git-ignored. Rotate any key that has ever been pasted into a chat.
- Tests: `python -m pytest` (92 tests) and `node src/smsfin/web/test_filters.js`, `test_ui.js`.

## Layout
`src/smsfin/` program · `tests/` · `scripts/` Task Scheduler install/uninstall.

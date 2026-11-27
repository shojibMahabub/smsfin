# Changelog

## 1.0.0
- Telegram reports are written as a first-person financial-analyst briefing (offline fallback included); ledger CSV attached.
- Transfer direction, duplicate-notification handling, editable categories, redesigned dashboard, Bangla-digit and "hh:mm PM" SMS fixes.
- Production hardening: rotating logs, single-instance lock, Telegram retry/backoff, SQLite WAL, config validation, scheduler heartbeat and database integrity check in `doctor`, hidden-window hourly task with restart-on-failure, daily backups.

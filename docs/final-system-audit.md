# Final system audit

Scope: full audit of the repository, with fixes made and verified where stated. Labels: VERIFIED, PARTIALLY VERIFIED, NOT TESTED.

## Findings and what was done

| # | Finding | Action | Status |
| --- | --- | --- | --- |
| 1 | No DB-level uniqueness for emails, enrollments, memberships, active cards | Migration 0008 (guarded) + service checks | VERIFIED |
| 2 | Student could hold two active enrollments in one course; no section transfer | Enroll 409 + `transfer` endpoint, UI uses it | VERIFIED |
| 3 | Race conditions returned 500 | Savepoints, mapped to 409 | VERIFIED |
| 4 | SQLite lock errors under parallel scans | WAL, busy_timeout | VERIFIED (SQLite) |
| 5 | Simulator used a separate path from the terminal | Simulator now calls the device routes via `X-Simulated-Device`; auto-enroll removed; simulation devices only | VERIFIED (scenario 1b, e2e) |
| 6 | Heartbeat conflated with last_seen | `/device/heartbeat`, `last_heartbeat_at`, inactive link state | VERIFIED |
| 7 | Test recognizer could be installed in production | Production guard | VERIFIED |
| 8 | No security headers | Middleware | VERIFIED |
| 9 | No demo data separation or safe reset | `app.demo` with marker, own DB, refuses prod | VERIFIED |
| 10 | No admin diagnostics | `/system/diagnostics` + page | VERIFIED |
| 11 | No backup tool | `backup_db` | VERIFIED on a copy |
| 12 | Student list unpaginated | pager | VERIFIED (e2e) |
| 13 | Firmware had no camera path, heartbeat or retry | Controller rewritten | NOT TESTED on a board, request contract VERIFIED by tests |
| 14 | Hardware docs mixed confirmed and assumed pins | Rewritten with TO BE CONFIRMED labels | n/a |

## Remaining gaps (honest list)

No Campus/Floor model; lecturer management UI is shallow; real face recognition never run in this audit; no real webcam test; no compile of any sketch; PostgreSQL untested; the owner's real database was unavailable so preservation is shown on a legacy-schema copy only; no liveness detection.

See also: `database-integrity.md`, `final-testing-guide.md`, `production-readiness.md`, `../hardware/README.md`.

# Final system audit

Labels: VERIFIED, PARTIALLY VERIFIED, NOT TESTED, FAILED. See `final-testing-guide.md` for the commands.

| # | Area | Finding / action | Status |
| --- | --- | --- | --- |
| 1 | DB integrity | Partial unique indexes for e-mail, student number (both case-insensitive), active card, enrollment, memberships, lecturer assignments; race handling returns 409 | VERIFIED (SQLite, PostgreSQL) |
| 2 | Existing data | Migrations skip an index rather than delete or merge; read-only `integrity_report` lists duplicates | VERIFIED on copies; **your real database NOT TESTED** (none present here) |
| 3 | Section transfer | History and attendance preserved | VERIFIED |
| 4 | Simulator | Uses the real device routes and services, no direct attendance insert | VERIFIED |
| 5 | Test doubles | Not importable from `app/`, no route, e2e server refuses production | VERIFIED |
| 6 | Locations | University > Campus > Building > Floor > Room > Device, CRUD, activate/deactivate rules, additive migration, UI | VERIFIED (API tests, browser test, migration on legacy copy) |
| 7 | Real recognizer | Models install and load; real enroll/verify/reject paths run on public sample photos | PARTIALLY VERIFIED (pipeline yes; accuracy NOT TESTED) |
| 8 | Accuracy / threshold | 0.363 is an uncalibrated default; no FAR/FRR measured | NOT TESTED |
| 9 | Liveness | None implemented; documented as unprotected against photos and screens | FAILED (absent) |
| 10 | Consent / revocation / retention | Consent required, revocation enforced at verification, only an encrypted preview stored, encrypted embeddings, retention command | VERIFIED |
| 11 | HTTPS backend side | Device protocol over TLS with chain and host checks, bad CA / host / expiry refused | VERIFIED (OpenSSL client) |
| 12 | HTTPS on the ESP32 | Written, guarded by a test against `setInsecure`, not compiled | NOT TESTED |
| 13 | PostgreSQL | Migration chain, downgrade, dump/restore, full test suite | VERIFIED on a throw-away PostgreSQL 16; SQLite→PostgreSQL data copy NOT TESTED |
| 14 | Backups | online backup, verify, restore, script; off-host upload | PARTIALLY VERIFIED (off-host NOT TESTED) |
| 15 | Bug found: manual sessions late in the day | Default 45-minute window wrapped past midnight and returned 422; now clamps to 23:59:59 | VERIFIED (unit test) |
| 16 | Bug found: migration 0002 on PostgreSQL | SQLite-only default fixed | VERIFIED |
| 17 | Firmware | Contract tests against backend; compile commands documented | compile NOT TESTED |
| 18 | Production readiness | See `production-readiness.md` | NOT READY |

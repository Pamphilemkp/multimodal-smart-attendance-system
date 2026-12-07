# Production readiness

**Verdict: NOT production-ready.** Automated tests, a clean build and a passing browser run show that the software behaves as designed on test data. They do not show that the recognizer is accurate, that the boards work, or that the deployment is secure. The blockers are listed at the end and are not optional.

## Controls in place (VERIFIED by tests unless marked)

| Area | State |
| --- | --- |
| Passwords | Argon2 hashes |
| Sessions | JWT in HttpOnly cookie, CSRF token on writes, login rate limiting |
| Devices | per-device key, only SHA-256 stored, shown once; 401 without a key, 403 on mismatch; rate limits; deactivated device → 401 |
| Simulator | accepted only if enabled, never in production, admin only, simulation-mode device only |
| Test doubles | scripted recognizer cannot be installed in production; demo/seed commands refuse production; no route exposes deterministic enrollment |
| Headers | nosniff, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store` on `/api/`, HSTS when `ENVIRONMENT=production` |
| Uploads | type/decode check, size cap, not stored |
| Camera URL fetch | http/https only, blocks link-local and metadata hosts, optional allow-list |
| Biometrics | consent required, revocation deletes templates and blocks use, embeddings encrypted, only a small encrypted preview kept for the student page (see `privacy-and-security.md`) |
| Audit log | academic, device, consent and face events |

## 1. HTTPS

- Terminate TLS in a reverse proxy (`deploy/Caddyfile.example`; nginx works the same). Bind uvicorn and Next.js to `127.0.0.1`. Set `ENVIRONMENT=production`, `COOKIE_SECURE=true`, `CORS_ORIGINS` to the https origin.
- Devices call the same https origin; certificate-chain and host-name validation are done by the ESP32 against the CA pasted into `config.h` (`hardware/README.md`). Never use `setInsecure()` or an `http://` URL in production; the sketch refuses both and a test guards it.
- A campus-internal host name needs a certificate from a CA the board trusts (campus CA) because public CAs will not issue for private names.
- **Limitations:** the board's TLS handling is not tested (no board); the CA is baked into firmware, so a CA change needs a reflash; ESP32 heap may limit frame size under TLS.

## 2. Database choice for the expected load

SQLite in WAL mode with a 15 s busy timeout handled 12 parallel scan retries plus 8 parallel uploads with no 5xx and exactly one attendance row. A classroom building where each terminal sends a scan and an upload per student, a few per minute per door, is far below what one SQLite writer sustains. SQLite is therefore **adequate for a single server with tens of terminals**, and it is simplest to back up. Move to PostgreSQL if you need: more than one application server, a managed/replicated database, point-in-time recovery, or heavy concurrent reporting. The whole test suite and the migration chain pass on PostgreSQL 16 (`database-integrity.md`), so the move is a configuration change plus a data copy, not a rewrite.

### PostgreSQL migration strategy (procedure; the data copy itself is NOT TESTED)

1. Back up SQLite (`backup_db backup`), stop the API.
2. Create an empty PostgreSQL database and user; set `DATABASE_URL=postgresql+psycopg://user:pass@host/db` (add `psycopg[binary]` to the environment).
3. `alembic upgrade head` on the empty database to create the schema with all indexes.
4. Copy rows table by table in dependency order (`pgloader` with data-only mode, or a script reading SQLite and inserting with SQLAlchemy). Convert SQLite 0/1 to booleans and keep primary keys; reset each sequence afterwards (`SELECT setval(...)`). Student-number and e-mail duplicates must be cleaned first or the unique indexes will refuse the load.
5. Compare row counts per table and run `integrity_report`-style queries; start the API and check **System diagnostics**.
6. Keep the SQLite file untouched as the rollback.

## 3. Backups, off-host copies, restore, health

- **Automated backup:** `deploy/backup.sh` (cron or systemd timer) runs `backup_db backup` (SQLite online backup API, integrity-checked), `backup_db verify`, optional `rclone copy` to an off-host remote, and deletes local copies older than `KEEP_DAYS`. It was run against a copy of a test database and produced a verified file; the **off-host step was not executed** (no remote here).
- **Off-host storage:** send to an encrypted remote (rclone crypt, restic, or an encrypted bucket) in a different failure domain. **Back up `FACE_EMBEDDING_KEY`, `SECRET_KEY` and `JWT_SECRET` separately from the database backups**: without the embedding key every face template is unreadable.
- **Restore:** stop the API → `python -m app.scripts.backup_db verify FILE` → `python -m app.scripts.backup_db restore FILE --confirm-overwrite` (keeps the replaced file as `*.before-restore-<time>`) → start the API → check diagnostics. Tested end to end, including refusal without confirmation and refusal of a corrupt backup. **Rehearse a restore on a spare machine every quarter.**
- **PostgreSQL:** `pg_dump -Fc` and `pg_restore` round trip tested on a throw-away server; scheduling and off-host storage are the same as above.
- **Health checks:** `GET /api/v1/health` for load balancers; **System diagnostics** (admin) for database, migrations, indexes, recognizer, devices; the admin page also shows heartbeats per device. External monitoring and alerting are not set up.

## 4. Production migration procedure

1. Announce a short maintenance window. 2. Backup + verify + `integrity_report` + `rehearse` on a copy. 3. Stop the API. 4. `alembic upgrade head` (read every `SKIPPED` line). 5. Start the API, open System diagnostics, run one scan on a test device. 6. If anything is wrong, stop and restore the backup (SQLite downgrades do not remove new tables).

## Blockers (all open)

| Blocker | Why it matters |
| --- | --- |
| Face recognition not evaluated on real participants | no measured false-accept/false-reject rate; threshold 0.363 is the model authors' default |
| No liveness / anti-spoofing | a printed photo or screen may pass |
| Firmware never compiled or run on boards | the hardware path is unproven |
| ESP32 TLS never exercised | chain validation, heap and clock behaviour unverified |
| Your real database not migrated or tested | only copies and a synthetic legacy schema were used |
| No security review or penetration test | internal review only |
| No monitoring, alerting, or tested off-host backup | failures would go unnoticed |
| Consent wording, retention period, data-protection approval | policy decisions the school must make |


## Go-live check

`python -m app.scripts.preflight` (read-only) reports PASS/WARN/FAIL for production flags, CORS, migrations, models, integrity indexes, demo-flag, enrolled faces and terminal heartbeats. It checks the server only. Physical bring-up is in `hardware/CONNECT_PHYSICAL.md`.

# Production readiness

Verdict: **not ready for unattended production use.** Software controls below are VERIFIED; the items under "Blockers" are not.

## Controls in place

| Area | State |
| --- | --- |
| Passwords | Argon2 hashes |
| Sessions | JWT in HttpOnly cookie, CSRF token on writes |
| Devices | per-device key, only SHA-256 stored, shown once; 401 without key, 403 on mismatch; rate limits per device |
| Simulator | accepted only if `simulation_enabled`, never in production, admin only, simulation-mode device only |
| Test doubles | `set_recognition_adapter` raises under `ENVIRONMENT=production`; seed/demo commands refuse production |
| Headers | nosniff, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store` on `/api/` |
| Uploads | type/decode check, size cap, not stored |
| Camera URL fetch | http/https only, blocks link-local, metadata hosts, optional allow-list (SSRF) |
| Audit | academic and device changes logged |
| Backups | `python -m app.scripts.backup_db backup` / `rehearse` |
| SQLite | WAL + busy timeout (single-writer; fine for one classroom building, not for many writers) |

## Checklist before go-live

1. Set `ENVIRONMENT=production`, a long random `SECRET_KEY`, `simulation_enabled` off, secure cookies, HTTPS in front (reverse proxy). Plain HTTP between a board and the server exposes the device key on the LAN: use a trusted network or terminate TLS (the ESP32 sketch uses plain `http://`; TLS is NOT implemented).
2. Back up, rehearse and run `alembic upgrade head`; review skipped-index messages.
3. Check **System diagnostics** is green.
4. Rotate any device key that was pasted anywhere; never commit `config.h`.
5. Restrict `CAMERA_ALLOWED_HOSTS` if server-side capture is used.

## Blockers / not done

- Firmware not compiled or run on hardware.
- Recognition accuracy and threshold uncalibrated; no liveness/anti-spoof (a photo of a face may pass).
- PostgreSQL not exercised; SQLite is a single-node choice.
- Students have no login; lecturer management UI is basic; no Campus/Floor model.
- No external monitoring, log shipping, or automated off-host backups.
- Privacy: face templates are biometric data; obtain consent and set a retention policy (see `privacy-and-security.md`).

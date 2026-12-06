# Privacy and security

Running this software does not make the deployment legal. A school that photographs minors, or that stores a biometric template of any student, needs its own approval path: the school policy, the applicable law, and a parent or guardian authorization where the law requires one. Purpose limitation in the database is not a substitute for that approval.

## Purpose

Face templates are enrolled for attendance verification only. The consent record uses the purpose `attendance_verification`. The same templates are not a general identification gallery. The verifier never searches "who is this face" across students. The card picks the student, and the face check accepts or rejects that student.

Students who cannot or should not use biometrics still need a way to be marked present. Staff record that with manual attendance, a reason of at least 8 characters, and an audit log. Manual attendance does not relabel a failed face check as `FACE_VERIFIED`.

## What is stored

| Data | Handling |
| --- | --- |
| Staff passwords | Argon2id hash. Never logged, never returned |
| Device API keys | SHA-256 hash. The secret is shown once at creation or rotation |
| Refresh tokens | SHA-256 hash. The cookie holds the secret |
| Face photos | Decoded in memory and discarded. Not stored by default |
| Face embeddings | Fernet ciphertext under `FACE_EMBEDDING_KEY`. Omitted from student API responses |
| Card UID | Normalized text. It is an identifier, so treat exports as personal data |
| Audit log | Actor, action, entity, timestamp, and short metadata. Do not put images or embeddings in that metadata |

## Access control

- Staff sessions are HttpOnly cookies. The access token expires (default 15 minutes). The refresh token expires (default 7 days) and is revoked on logout.
- Cookie mutations require a double-submit CSRF token. Device calls use the API key and are exempt from that cookie.
- Teachers read records, can record manual attendance, and can open or close a session only for a class and course they are assigned to. Administrators change enrollment, cards, devices, classes, courses, timetables, and settings, and can correct a record with a reason. A correction does not rewrite `rfid_scanned_at`.
- Login is rate-limited. Device scan, image, and capture routes are rate-limited per device. Errors shown to clients are short messages, not stack traces.
- CORS origins come from `CORS_ORIGINS`. A wildcard origin is rejected because cookies are used.
- `COOKIE_SECURE` must be true when the site is served over HTTPS.

## Retention and backups

The school decides how long attendance rows, audit rows, and templates are kept. Deactivating a student stops new matches and keeps history. Deleting a face enrollment removes the templates and revokes consent. Database backups contain the encrypted embeddings and the card UIDs, so a backup is still personal data. Protect the backup and the Fernet key separately. Losing the key makes the embeddings unreadable. Rotating the key requires re-enrollment; there is no silent re-encrypt tool.

## Residual risks

- No liveness check. A photo or a screen can be presented to the camera.
- The cosine threshold is uncalibrated until the school runs the procedure in [face-recognition.md](face-recognition.md).
- A stolen device API key can submit scans until an administrator rotates it.
- Serial RFID, if enabled, trusts the machine that owns the COM port. Keep that port on a machine the school controls.
- The Local testing page calls the real scan service with the administrator session. It does not receive device API keys. It is off unless `DEV_RFID_SIMULATION=true`, and it is forced off when `ENVIRONMENT=production`.

## Logging

Application logs may include device ids, result codes, and session ids. They must not include passwords, API keys, raw images, or embeddings. Review any new log line against that list.

# Database integrity

Status labels: **VERIFIED** (automated test or scripted run in this repo), **NOT TESTED**.

## Constraints enforced by the database

Migration `0008_integrity_indexes` (partial unique indexes, additive, no row changed):

| Index | Rule | Status |
| --- | --- | --- |
| `uq_students_email_lower` | one student per `lower(email)` (null allowed) | VERIFIED (SQLite) |
| `uq_rfid_one_active_per_student` | at most one active card per student | VERIFIED |
| `uq_student_class_active` | one active membership per student and section | VERIFIED |
| `uq_enrollment_active_course` | one active enrollment per student and course | VERIFIED |
| `uq_teacher_class_active`, `uq_teacher_course_active` | no duplicate active lecturer assignments | VERIFIED |
| Pre-existing | RFID UID unique; `(device_node_id, event_id)` unique; one attendance row per `(student_id, attendance_session_id)` | VERIFIED |

Each index is created only if existing rows already satisfy it; otherwise that index is skipped with a printed message and the System diagnostics page lists it as missing. Clean the duplicates, then run `alembic upgrade head` again. Re-running is idempotent. `downgrade` drops the indexes and the `device_nodes.last_heartbeat_at` column.

## Application rules (in addition to the indexes)

- Student create/update normalizes email (trim, lower-case) and returns 409 on a duplicate.
- Enrolling a student who already has an active enrollment in the same course returns 409 "Use Transfer". Race conditions on the unique index are caught inside a savepoint and returned as 409, not 500.
- **Section transfer:** `POST /api/v1/academic/enrollments/{id}/transfer` `{school_class_id}` ends the old enrollment, moves the class membership, creates the new enrollment and writes audit `enrollment.transferred`. Editing the class of an active enrollment calls the same path. History is kept (old row inactive, not deleted).
- Replacing a student's RFID card deactivates the old one rather than deleting it.

## Concurrency

SQLite runs with WAL, `busy_timeout=15000`, `synchronous=NORMAL`. Tests drive real HTTP (uvicorn + httpx): 12 parallel retries of one event id yield one pending session; 8 parallel image uploads yield one attendance row and `ALREADY_MARKED` for the rest; no 5xx. VERIFIED on SQLite only. PostgreSQL has not been run (NOT TESTED); the indexes are standard partial unique indexes and should port, but expression-index and savepoint behaviour must be rehearsed.

## Migration safety

Rehearsed on a copy of a legacy-schema database: three students preserved, the duplicate-email index skipped, re-run idempotent, downgrade clean, fresh chain OK. The owner's real database was not available here, so run before upgrading it:

```bash
cd backend
python -m app.scripts.backup_db backup          # online backup + integrity_check, never overwrites
python -m app.scripts.backup_db rehearse        # migrates a COPY and reports skipped indexes
# add --db /path/to/attendance.db to either command to name the file explicitly
alembic upgrade head
```

## Known gaps

- No Campus or Floor entity exists; Building → Classroom is the deepest location model.
- `alembic check` reports pre-existing unique-constraint noise unrelated to 0008.

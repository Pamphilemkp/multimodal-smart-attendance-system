# Database integrity

Status labels: **VERIFIED** (automated test or scripted run in this repo), **NOT TESTED**.

## Your real database: what was and was not done

- **Where it is:** with no `backend/.env`, the application uses `DATABASE_URL=sqlite:///./data/attendance.db`, i.e. `backend/data/attendance.db`. If your `backend/.env` sets `DATABASE_URL`, that wins. **No `attendance.db`, no `.env` and no other application database exists in this build environment**, so your real database was never opened, migrated or modified here. Anything below about "your database" is a procedure to run on your machine, and it is **NOT TESTED against your data**.
- **Find yours:** `grep DATABASE_URL backend/.env` (or look in `backend/data/`).

### Procedure before upgrading your real database

Run from `backend/`, with the API stopped (or at least idle). None of these commands changes the real file except the last.

```bash
python -m app.scripts.backup_db backup                       # consistent online copy -> data/backups/, integrity-checked, never overwrites
python -m app.scripts.backup_db verify data/backups/<the file>
python -m app.scripts.integrity_report                       # READ-ONLY: duplicates by student number, e-mail, cards, enrollments, attendance
python -m app.scripts.backup_db rehearse                     # migrates a COPY in a temp folder and reports skipped indexes
alembic upgrade head                                         # only after the report and rehearsal look right
python -m app.scripts.integrity_report                       # confirm
```

(`--db /path/to/attendance.db` on `backup`, `rehearse` and `integrity_report` names the file explicitly.)

### Duplicate student numbers and e-mails: what to do

`integrity_report` lists, without printing passwords, hashes or biometric data, each group of rows that would violate a rule: student number (case-insensitive), e-mail (case-insensitive), more than one active card per student, duplicate active enrollments or class memberships, and two attendance rows for one student and session.

Migrations **never delete, merge or edit** rows. If a rule would be violated, that single index is **skipped**, a `SKIPPED ...` line is printed, the System diagnostics page lists the index as missing, and the application still blocks *new* duplicates in its own code. To finish:

- **E-mails that differ only by case** (`Ann@x.com`, `ann@x.com`): they are the same address. Decide by looking at the two student rows whether they are one person entered twice or two people sharing a mailbox. If one person: keep the row with the attendance, cards and enrollments, move or re-enter anything on the other, then give the spare row a different e-mail (or clear it) through the student edit page and deactivate it. If two people: give each their own address, or clear one. Do not delete a student who has attendance: use deactivate.
- **Student numbers that differ only by case or spaces:** same decision; fix the wrong one on the student edit page.
- After cleaning, run `alembic upgrade head` again: the skipped indexes are created on the second run.

### After the migration: enforcement demonstrated

`tests/test_integrity.py` shows the database itself (not only the API) refusing, via raw inserts that bypass the services: a duplicate e-mail ignoring case, a duplicate student number ignoring case, a duplicate RFID UID, a second active card for one student, a second active enrollment in a course, a duplicate class membership and a second attendance row for one student and session. New registrations through the API return HTTP 409 for a duplicate normalized e-mail or student number (`test_student_email_is_unique_ignoring_case`, `test_student_number_is_unique_ignoring_case_and_new_duplicates_cannot_be_created`). Concurrency: 12 parallel retries of one event create one pending session; 8 parallel uploads create one attendance row (real HTTP, SQLite and PostgreSQL).

### What was verified on copies

A legacy-schema copy (revision 0007, 3 student rows, two with e-mails differing only by case): upgrade reached head, the e-mail index was skipped with a message, the other indexes were created, all rows were still present, a second upgrade changed nothing, `backup_db rehearse` left the original untouched. Rehearsals with buildings, rooms and a device (`tests/test_locations.py`) show those rows are unchanged by migration 0010. **Not verified:** a copy that contains attendance, card, user and face-template rows from your real use. The migrations only add indexes, empty tables and nullable columns, so they do not read or rewrite those rows, but run the rehearsal on your own file to prove it.

## Constraints enforced by the database

| Index / constraint | Rule | Migration |
| --- | --- | --- |
| `uq_students_email_lower` | one student per lower-case e-mail (NULL allowed) | 0008 |
| `uq_students_number_upper` | one student per upper-case student number | 0009 |
| `uq_rfid_one_active_per_student` | at most one active card per student | 0008 |
| `uq_student_class_active`, `uq_enrollment_active_course`, `uq_teacher_class_active`, `uq_teacher_course_active` | no duplicate active links | 0008 |
| `uq_floor_building_level` | one floor per level in a building | 0010 |
| pre-existing | RFID UID unique; `(device_node_id, event_id)` unique; one attendance row per `(student_id, attendance_session_id)`; codes unique | earlier |

## Location hierarchy (migration 0010)

University → Campus → Building → Floor → Room → Device. New tables `universities`, `campuses`, `floors`; new **nullable** columns `buildings.campus_id` and `classrooms.floor_id`. Existing buildings, rooms and devices keep working unlinked. Created with `ALTER TABLE ... ADD COLUMN` so SQLite never rebuilds referenced tables. Rules, all tested: children only under active parents; a parent cannot be deactivated while it has active children (including via `PATCH is_active`); a device must be assigned to an existing active room; a room cannot be deactivated while it has an active device; a room's floor must belong to its building. **SQLite downgrade** only clears the new links and keeps the tables (SQLite cannot drop a foreign-key column without rebuilding referenced tables); the real rollback is the pre-upgrade backup.

## Section transfer

`POST /api/v1/enrollments/{id}/transfer` ends the old enrollment (kept as an inactive row), moves the class membership, creates the new enrollment and audits `enrollment.transferred`. `tests/test_integrity.py::test_transfer_keeps_enrollment_history_and_existing_attendance` records an attendance row, transfers, and shows the history row remains and attendance count is unchanged.

## PostgreSQL

The full migration chain, a downgrade/upgrade of the last two revisions, and `pg_dump -Fc` / `pg_restore` ran on a throw-away **PostgreSQL 16.15**. Running the migrations on PostgreSQL found and fixed one SQLite-only default in `0002` (`DEFAULT 0` on a boolean). The complete backend suite then ran against that PostgreSQL database with `TEST_DATABASE_URL`: **148 passed, 0 failed, 0 skipped** (143 passed and 5 real-photo tests skipped when no photos are supplied), including the real-HTTP concurrency tests; this also found and fixed two SQLite-only assumptions in System diagnostics. Not tested: moving existing SQLite data into PostgreSQL (see `production-readiness.md`), a long-running multi-writer load test, and connection-pool tuning.

## Known gaps

- `alembic check` reports pre-existing unique-constraint noise unrelated to these migrations.
- No Campus/Floor data is imported for existing buildings; an administrator links them on the **Locations** page.

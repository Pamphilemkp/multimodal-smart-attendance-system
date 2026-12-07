# Implementation report

The Multimodal Smart Attendance System is implemented in this repository as a FastAPI backend and a Next.js dashboard. Hardware integration is not complete. No recognition accuracy percentage is claimed.

## What was built

- Staff authentication with Argon2id, short-lived JWT access cookies, hashed refresh tokens, and double-submit CSRF. Teachers and administrators have different write permissions. Login is rate-limited.
- Students, classrooms, RFID cards, and device nodes. Device API keys are hashed and shown once. Deletion deactivates the row.
- The RFID decision flow: normalize the UID, open a timed session, compare one fresh image with that student's templates only, and insert attendance in the same transaction when both checks succeed.
- Result codes for the firmware: `STUDENT_NOT_FOUND`, `VERIFICATION_PENDING`, `FACE_VERIFIED`, `FACE_MISMATCH`, `NO_FACE_DETECTED`, `MULTIPLE_FACES_DETECTED`, `CAMERA_ERROR`, `SESSION_EXPIRED`, `ALREADY_MARKED`, `DEVICE_ERROR`.
- Duplicate attendance is blocked by a unique constraint on student, classroom, and school-local date. Device retries are blocked by a unique `(device, event_id)` row.
- Manual attendance requires a reason and writes an audit log. It does not convert a failed session into `FACE_VERIFIED`.
- OpenCV 4.14 YuNet and SFace, cosine similarity, Fernet-encrypted embeddings, consent rows, and a model download script. Only a small encrypted preview is kept for the student page.
- Camera providers for a configured HTTP URL, a direct upload, and an optional local USB camera. An optional serial reader parses `RFID:<uid>` and calls the same scan service.
- Reports, CSV export, dashboard counts from the database, and a development RFID page that is disabled in production.
- A JavaScript dashboard with login, overview, students, RFID, classrooms, devices, attendance, reports, activity, settings, and the development simulation. Empty, loading, and error states are in the pages. Cookies stay HttpOnly. The browser does not use `localStorage` for the session.

## Migration

Alembic revision `0001_initial` is the head. It was applied to `backend/data/attendance.db` during the local smoke test:

```text
python -m alembic upgrade head
python -m alembic current
0001_initial (head)
```

The SQLite file is gitignored. Pytest applies the same migration to a temporary database and checks the columns against the SQLAlchemy metadata.

## Backend tests

Command: `python -m pytest` in `backend/` with the project virtualenv (CPython 3.14.10).

```text
......................                                                   [100%]
=============================== warnings summary ===============================
.venv/lib/python3.14/site-packages/fastapi/testclient.py:1
  StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.

22 passed, 1 warning in 1.66s
```

The warning comes from Starlette's bundled `TestClient` importing `httpx`. The tests pass. `httpx2` was not added, because the installed FastAPI and Starlette stack still runs on `httpx` and changing the HTTP client was not required.

The blank-image YuNet test ran here because the OpenCV Zoo files were downloaded into `backend/models/` (gitignored). Result: `no_face`, face count 0. CI skips that test when the files are absent. A separate test points the real adapter at an empty directory and asserts the outcome is an error, not a match.

## Frontend

`npm run lint` completed with no errors. `npm run build` (Next.js 16.5.0) compiled and generated the login page, the dashboard routes, and the dynamic student page.

`postcss` was raised from 8.5.6 to 8.5.34 so `npm audit` reports no known vulnerabilities. ESLint 9.39.2 printed an upstream deprecation notice at install time. The linter still runs.

## Local smoke test

The API was started with uvicorn on `127.0.0.1:8000`.

- `GET /api/v1/health` returned `{ "status": "ok" }`.
- `GET /api/v1/ready` returned ready, with the database up and the recognition models loaded. The message states that the cosine threshold is an uncalibrated starting point.
- `/openapi.json` lists 44 paths under the title Multimodal Smart Attendance System. `/docs` is the FastAPI UI.
- `bootstrap_admin` created an administrator from `ADMIN_PASSWORD` in the environment. A second run reported that the account already exists and did not change the password.

Chrome then drove the dashboard at `http://127.0.0.1:3000`: sign-in, overview numbers from the API, create a student, create a classroom, create a device and see the API key once, assign a card UID typed with a colon and confirm the stored uppercase form, open attendance, reports, activity, settings, and the RFID simulation page, reopen the overview, open the mobile menu at 390 px, and sign out back to the login page. That pass succeeded.

## Functional now

An operator on a machine with Python 3.14 can migrate, create an administrator, enroll a face from a validated image when the ONNX files are present, assign a card, and process a scan through the API or the development page. A match creates one attendance row. A mismatch, a missing face, a bad image, an expired session, or an unknown card does not.

## Still needs hardware

- RC522 reads, 3.3 V level shifting, and the `RFID:` serial line on the Uno.
- ESP32-CAM firmware. The CameraWebServer upload on core 2.0.11 failed in boot mode. The capture URL stays configurable because `/capture` is not verified.
- The proposed CAM-to-WROOM UART wiring and the WROOM's final pins.
- LCD, LED, and buzzer behavior, which stay in firmware.
- A threshold chosen from genuine and non-match captures in the real room.

The bench checklist is in [hardware-integration.md](hardware-integration.md).

## Dependencies

Pinned versions installed on Python 3.14.10. Wheels were available (OpenCV publishes `cp37-abi3`, which installs on 3.14). Python was not downgraded.

| Package | Pin |
| --- | --- |
| fastapi | 0.165.1 |
| uvicorn | 0.55.0 |
| sqlalchemy | 2.1.9 |
| alembic | 1.20.1 |
| pydantic | 2.14.4 |
| pydantic-settings | 2.11.0 |
| argon2-cffi | 25.1.0 |
| cryptography | 51.0.1 |
| opencv-python-headless | 4.14.0.94 |
| numpy | 2.5.5 |
| httpx | 0.29.0 |
| pyserial | 3.5 |
| PyJWT | 2.15.1 |
| python-multipart | 0.0.34 |
| email-validator | 2.4.0 |
| pytest | 9.2.0 |

OpenCV 5.1 also publishes an abi3 wheel. It was not selected. The cosine metric and the 0.363 starting threshold were verified on the 4.14 `FaceRecognizerSF` API, and that is the API this adapter calls.

The developer machine is Python 3.14.7. This workspace used 3.14.10. Both are CPython 3.14.

## Definition of done

| Item | State |
| --- | --- |
| Backend and frontend structure | Done |
| Backend starts | Done, uvicorn on this Linux VM. PowerShell commands are in the root README |
| SQLite through Alembic | Done, `0001_initial (head)` |
| API docs | Done, `/docs` and `/openapi.json` |
| Administrator login | Done |
| Create a student | Done |
| Assign an RFID card | Done |
| Enroll a face with consent | Done. Tests use the scripted adapter. The real YuNet detector ran on a blank image and returned no face. A live enrollment still needs the model files on that machine |
| RFID scan opens a session | Done |
| Image checked against the selected student | Done, including a test that another student's template is not compared |
| Match creates attendance | Done |
| Mismatch and other failures do not | Done |
| Duplicate attendance prevented | Done, constraint and transaction |
| Device can poll the result | Done |
| Dashboard reads the API | Done, exercised in Chrome |
| Automated tests | Done, 22 passed |
| Electronics protocol | Done, [device-communication-protocol.md](device-communication-protocol.md) |

Hardware integration is not done.

## Academic sessions (later change)

Revision `0002_academic` adds classes, courses, enrollments, teacher assignments, timetable entries, attendance sessions, RFID card history, and the official timestamp columns. It was applied to a copy of `backend/data/attendance.db` and then to that file. Existing rows were kept: 1 user, 5 students, 1 RFID card, 3 devices, 0 attendance records, before and after. The file was not deleted.

New attendance is unique per student and session. Older rows stay unique per student, classroom, and school-local date. The RFID time is the server clock at scan time. Display uses `Asia/Nicosia` through `zoneinfo` and `tzdata`.

A later pytest run, `cd backend` then `.venv/bin/python -m pytest --tb=line`, reported `40 passed, 1 warning`. The warning is the same Starlette `httpx` notice. There were 0 failures and 0 skips. `npm run lint` in `frontend` exited 0. `npm run build` compiled Next.js 16.5.0 and listed the new `/teaching` and `/academics` routes. The dashboard was not exercised in a browser during this later change.

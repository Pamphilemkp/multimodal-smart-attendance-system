# Multimodal Smart Attendance System

A school attendance desk where an RFID card identifies one student and a camera checks that student's own enrolled face template. Attendance is stored only when both checks succeed, and only for the course session that is open in that classroom. A failed check does not create a row. Opening a session does not mark the class present.

The official attendance time is the UTC clock on the API server at the moment the RFID request is processed. The dashboard and CSV show that instant in the school timezone (`Asia/Nicosia` unless `SCHOOL_TIMEZONE` says otherwise). A browser clock or a device clock is not accepted.

This repository is a monorepo:

- `backend/` is a Python 3.14 FastAPI service. It owns records, RFID lookup, academic structure, attendance sessions, face enrollment and verification, the API, and reports. SQLite is the default database. The SQLAlchemy models are written so PostgreSQL can replace it through `DATABASE_URL`.
- `frontend/` is a Next.js App Router dashboard in JavaScript. It reads and writes only through the Python API. It does not have its own database.
- `docs/` is the contract for software and for the electronics team.

The electronics team owns the Arduino, RC522, ESP32 boards, LCD, LEDs, buzzer, and firmware. This software returns status codes. It does not drive GPIO. Physical integration is not complete and is not claimed as tested.

## How a mark is made

1. A teacher, or an administrator, opens one attendance session for a timetable lesson or, with a written reason, outside the timetable. Nobody is marked present by that action.
2. The node reads a card UID and sends it with its own `device_id` and a unique `event_id`. The development simulator can send the same body, but only when an administrator is signed in and `DEV_RFID_SIMULATION=true`. It does not use a device API key.
3. The server stamps the request with its own UTC time, normalizes the UID, and looks up one active card. An unknown card, an inactive card, or an inactive student returns `STUDENT_NOT_FOUND`.
4. The server then checks the device's classroom. There must be exactly one open session in that room, and the student must belong to that session's class and course. Otherwise the result is `NO_ACTIVE_SESSION`, `SESSION_CLOSED`, `STUDENT_NOT_ENROLLED`, `CLASSROOM_MISMATCH`, or `AMBIGUOUS_SESSION`. The course is never guessed.
5. A passing scan opens a short verification session and returns `VERIFICATION_PENDING` plus a session id. The node, or the webcam page, submits one fresh image. The server compares it only with that student's templates.
6. A match creates one attendance row for that student and that session and returns `FACE_VERIFIED`. The row keeps the original RFID time, plus the later verification time and the time the row was saved. Anything else returns a failure code and creates no attendance.
7. A second successful check for the same student and the same session returns `ALREADY_MARKED`.

Staff can record manual attendance with a written reason. An administrator can correct a status, also with a written reason. Neither path rewrites the original RFID time or turns a failed face check into a verified one.

## Current status

Implemented and covered by automated tests: staff login, students, classes, courses, enrollments, teacher assignments, timetables with overlap checks, classrooms, devices, RFID assignment history, attendance sessions, verification, image checks, session-scoped duplicate prevention, device-event idempotency, manual override and correction with an audit log, reports, CSV export, the dashboard, and a development RFID plus webcam page.

Waiting on hardware, and not claimed as done:

- RC522 reads on the Arduino, including whether the Uno's 5 V signal pins are safe for the 3.3 V MFRC522.
- The ESP32-CAM upload. A CameraWebServer build on core 2.0.11 hit a boot-mode error. The capture URL is configured per device. Do not assume `/capture`.
- The proposed ESP32-CAM to ESP32-WROOM UART wiring. The WROOM's final role and pins are unconfirmed.
- LCD text, LED, and buzzer behavior on the real node. Firmware should branch on the result codes in [docs/device-communication-protocol.md](docs/device-communication-protocol.md).
- A threshold chosen from genuine and non-match photos of this school's students. The configured cosine threshold `0.363` is the OpenCV Zoo sample starting point.

## Stack

Versions below are the pins in this repository.

| Piece | Choice |
| --- | --- |
| API | FastAPI 0.165.1, Uvicorn 0.55.0, Python 3.14 |
| Data | SQLAlchemy 2.1.9, Alembic 1.20.1, SQLite by default |
| Validation | Pydantic 2.14.4, pydantic-settings 2.11.0 |
| Staff auth | Argon2id passwords, JWT access cookie, hashed refresh cookie, CSRF |
| Device auth | SHA-256 hash of an API key shown once |
| Face check | OpenCV 4.14 YuNet + SFace (`opencv-python-headless` 4.14.0.94), cosine threshold 0.363 |
| Time | `zoneinfo` plus the `tzdata` package, default zone `Asia/Nicosia` |
| Dashboard | Next.js 16.5.0, React 19.3.1, JavaScript, Tailwind CSS 4.3.5 |
| Tests | pytest 9.2.0. Frontend: `npm run lint`, `npm run build` |
| Hardware link | HTTP JSON and multipart, or an optional serial line `RFID:<uid>` |

MongoDB, Firebase, and Raspberry Pi GPIO are not used.

## Layout

```text
backend/app/
  api/v1/            HTTP routes, including device, staff, and development
  core/              settings, passwords, tokens, result codes, school time
  db/migrations/     Alembic revisions
  models/            tables
  schemas/           request and response models
  services/          attendance, sessions, academic structure, catalog
  recognition/       OpenCV YuNet + SFace adapter
  devices/           HTTP/USB camera and optional serial RFID reader
  scripts/           bootstrap admin, download models, calibration
  tests/             pytest, temporary SQLite, injected recognition adapter
backend/.env.example
backend/data/        SQLite file (gitignored) and .gitkeep
backend/models/      downloaded ONNX files (gitignored) and .gitkeep
frontend/            Next.js dashboard
frontend/.env.example
docs/                architecture, API, hardware, protocol, privacy, tests
```

## Prerequisites

Windows is the primary setup. The commands below are PowerShell.

- Python 3.14. This workspace was exercised with CPython 3.14.10. Use `py -3.14`.
- Node.js 22 and npm. Node 20 or newer can run Next.js 16. This workspace used Node 22.23.5 and npm 10.9.9.
- Git.
- The face stack installs from `backend/requirements.txt` (OpenCV headless, NumPy, and `tzdata` so `Asia/Nicosia` resolves on Windows).

Linux and macOS can use the same Python and Node commands if `python` is 3.14. Activate the virtual environment with `source .venv/bin/activate` instead of the PowerShell script. This repository was also executed on Linux for tests, lint, and the production frontend build. GPIO and serial hardware were not attached.

## Clone and branches

Remote:

```text
https://github.com/Pamphilemkp/multimodal-smart-attendance-system
```

```powershell
git clone https://github.com/Pamphilemkp/multimodal-smart-attendance-system.git
cd multimodal-smart-attendance-system
git status
git branch -vv
```

Inspect work before switching. `git switch` or `git checkout` refuses to overwrite files you have changed. If the working tree is dirty, commit or stash before changing branches. Do not use `git reset --hard` or `git clean` to discard local work.

The application lives on `cursor/multimodal-attendance-c06a`. `main` is only the initial commit.

## Environment files

| File | Tracked | What it is |
| --- | --- | --- |
| `backend/.env.example` | yes | Placeholders and comments. Safe to commit |
| `backend/.env` | no | Private backend configuration. Create it locally. Never commit it |
| `frontend/.env.example` | yes | Proxy target only. No secrets |
| `frontend/.env.local` | no | Private frontend file, only if you need a different proxy target |

Copy an example only when the private file is missing. Do not replace an existing `.env` or `.env.local`.

### Backend variables

Set these in `backend/.env`.

| Name | Required | Secret | Purpose |
| --- | --- | --- | --- |
| `ENVIRONMENT` | yes | no | `development` locally. `production` forces the RFID simulator off |
| `SECRET_KEY` | yes | yes | App secret. Long random string, different from `JWT_SECRET` |
| `JWT_SECRET` | yes | yes | Signs access tokens. Different from `SECRET_KEY` |
| `FACE_EMBEDDING_KEY` | yes | yes | Fernet key for embeddings |
| `DATABASE_URL` | yes | no, unless the URL has a password | Default `sqlite:///./data/attendance.db` |
| `CORS_ORIGINS` | yes | no | Explicit origins, for example `http://localhost:3000`. Not `*` |
| `SCHOOL_TIMEZONE` | yes | no | IANA name. Default `Asia/Nicosia` |
| `ADMIN_EMAIL` | for bootstrap | no | First administrator email. Not a password |
| `ADMIN_FULL_NAME` | for bootstrap | no | Display name |
| `ADMIN_PASSWORD` | for bootstrap | yes | Read by `bootstrap_admin` from the environment or a prompt. Not stored in source |
| `DEV_RFID_SIMULATION` | no | no | Default `false`. Set `true` only on a local development machine, then restart the API |
| `LATE_GRACE_MINUTES` | no | no | Minutes after the session start before a scan is late. Code default is 5 |

Other keys in `backend/.env.example` have safe defaults: cookie flags, token lifetimes, camera limits, recognition thresholds, and the optional serial reader (`RFID_SERIAL_ENABLED=false`).

Generate the three secrets yourself. Do not reuse an example value.

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### Frontend variable

| Name | Required | Secret | Purpose |
| --- | --- | --- | --- |
| `API_PROXY_TARGET` | no | no | Where Next.js proxies `/api`. Default `http://127.0.0.1:8000` |

The browser never receives device keys or the Fernet key.

## Git ignore

`.gitignore` ignores `.env`, `.env.local`, `.env.development.local`, `.env.production.local`, `.env.test.local`, and other `.env.*` files, and keeps `.env.example` tracked. It also ignores virtual environments, `__pycache__`, `node_modules`, SQLite files, `backend/data/*` except `.gitkeep`, uploads, biometric files, `*.onnx` model weights, logs, and Next.js build output. Source and the `.gitkeep` placeholders stay tracked.

`backend/.env` exists on a developer machine and is not in the Git index. No real environment file is tracked.

## Backend (PowerShell)

From the repository root, in the first terminal:

```powershell
cd backend
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `backend\.env` and replace the placeholder secrets. Then:

```powershell
python -m alembic upgrade head
$env:ADMIN_EMAIL = "admin@school.example"
$env:ADMIN_FULL_NAME = "School Administrator"
$env:ADMIN_PASSWORD = Read-Host "Administrator password"
python -m app.scripts.bootstrap_admin
python -m app.scripts.download_models
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`bootstrap_admin` reads `ADMIN_PASSWORD` or, in an interactive terminal, prompts. If that email already exists, the password is left unchanged. There is no password in source.

- Health: <http://127.0.0.1:8000/api/v1/health>
- Ready: <http://127.0.0.1:8000/api/v1/ready>
- Swagger: <http://127.0.0.1:8000/docs>
- OpenAPI: <http://127.0.0.1:8000/openapi.json>

Stop the server with Ctrl+C in that terminal.

## Frontend (second PowerShell terminal)

Both processes must be running.

```powershell
cd frontend
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm install
npm run dev
```

Open <http://127.0.0.1:3000>. The browser talks only to Next.js. Next.js proxies `/api` to `API_PROXY_TARGET` (default `http://127.0.0.1:8000`) so the session cookies stay on one origin.

Stop it with Ctrl+C.

## Daily workflow

1. Open the repository in Cursor.
2. Start the backend in one terminal and the frontend in another, using the commands above. Do not copy `.env` over a file that already exists.
3. Sign in as an administrator. Create a class, a course, a classroom, a device, a student, a card, and a timetable entry. Assign the student and the teacher. Open the lesson from **My classes**, then scan.
4. Run tests before handing work on: `python -m pytest` in `backend`, and `npm run lint` plus `npm run build` in `frontend`.
5. Schema changes go through a new Alembic revision. `python -m alembic upgrade head` applies forward revisions. Do not delete `backend/data/attendance.db` to "fix" a migration.
6. Keep local commits on a branch. Check `git status` before switching branches so uncommitted work is not overwritten.

## Tests

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pytest
```

```powershell
cd frontend
npm run lint
npm run build
```

Pytest uses a temporary SQLite file and a scripted face adapter. It does not read `backend/.env` when `ENVIRONMENT=test`, and it does not need a camera or an RFID reader. The development webcam page is for a person at the computer: after a simulated scan, the page requests the camera, counts down, and posts one JPEG to the existing verification route.

GitHub Actions runs the backend tests on Python 3.14 and the frontend lint and build on Node 22. See [docs/testing-plan.md](docs/testing-plan.md).

## Add a classroom node

1. Sign in as an administrator.
2. Create a classroom, a class, a course, and a timetable entry.
3. Create a device, assign the classroom, and set the camera capture URL the firmware actually serves.
4. Copy the API key when it is shown. It is stored only as a hash and is not shown again.
5. Program the node to follow [docs/device-communication-protocol.md](docs/device-communication-protocol.md).

An optional serial reader can feed the same RFID service. Set `RFID_SERIAL_ENABLED=true`, `RFID_SERIAL_PORT` (for example `COM3`), baud `115200`, and `RFID_SERIAL_DEVICE_ID` to a device that already exists. Each line is `RFID:<uid>` terminated by a newline. That path is unit-tested with a fake port. It has not been run against the Arduino.

## Development Simulation and the webcam

The page is labelled **Development Simulation**. It is hidden until both of these are true:

- `ENVIRONMENT` is not `production`
- `DEV_RFID_SIMULATION=true` in `backend/.env`

Leave the flag false until you choose to turn it on. Edit `backend/.env` yourself, save it, and restart Uvicorn. Do not enable it on a shared or production server. Production ignores the flag.

When it is on, an administrator picks a registered device (for the classroom) and a registered card, or types a UID. The request goes through the same scan service as hardware. If the result is `VERIFICATION_PENDING`, the page shows the student the server resolved and opens the webcam. Allow the camera prompt. The preview includes positioning text and a three-second countdown, then one JPEG is uploaded with the session id. The server returns the result code.

The camera works on `http://localhost` or `http://127.0.0.1`, and on HTTPS. Another `http` host will be blocked by the browser. Closing the panel or leaving the page stops the camera tracks.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `Activate.ps1` is blocked | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again |
| `pip` or import errors | The prompt should show `(.venv)`. Install `requirements-dev.txt` inside that environment |
| `ZoneInfo` cannot find `Asia/Nicosia` on Windows | Reinstall dependencies so `tzdata` is present. Do not replace the zone name with `UTC+2` |
| Migration error on startup | From `backend`, with the venv active, run `python -m alembic upgrade head`. Do not delete the database |
| Recognition says it needs configuration | Run `python -m app.scripts.download_models` and restart the API |
| Dashboard cannot reach the API | The API must be listening on port 8000, or `API_PROXY_TARGET` in `frontend/.env.local` must point at it |
| Login or CSRF failure | Use the dashboard origin, not a cross-origin call. Sign in again. Do not call staff POST routes without `X-CSRF-Token` |
| Port already in use | Stop the other Uvicorn or `npm run dev`, or you will talk to an old process |
| Simulator page explains how to enable itself | Set `DEV_RFID_SIMULATION=true` in `backend/.env` and restart. If `ENVIRONMENT=production`, it stays off |
| Camera permission denied or no camera | Allow the site camera, use localhost or HTTPS, and close other apps that hold the camera. The server will still reject a bad image with `CAMERA_ERROR`, `NO_FACE_DETECTED`, or `MULTIPLE_FACES_DETECTED` |
| Hardware does not respond | This software does not open the Arduino or the ESP32 by itself. Follow the hardware document. A missing capture URL returns `CAMERA_ERROR` |

Do not paste real secrets into issues, screenshots, or chat.

## Further reading

- [docs/architecture.md](docs/architecture.md)
- [docs/api-contract.md](docs/api-contract.md)
- [docs/device-communication-protocol.md](docs/device-communication-protocol.md)
- [docs/hardware-integration.md](docs/hardware-integration.md)
- [docs/face-recognition.md](docs/face-recognition.md)
- [docs/privacy-and-security.md](docs/privacy-and-security.md)
- [docs/testing-plan.md](docs/testing-plan.md)
- [docs/implementation-report.md](docs/implementation-report.md)

# Multimodal Smart Attendance System

A university attendance desk where an RFID card identifies one student and a camera checks that student's own enrolled face template. Attendance is stored only when both checks succeed, and only for the course session that is open for that class. A failed check does not create a row. Opening a session does not mark the class present.

The academic records follow the public shape of Cyprus International University. This software is not an official CIU product. A faculty or school is known by its name, such as Faculty of Engineering or School of Applied Sciences, and may have an optional short code that this app does not treat as an official CIU code. A department is also known by its name, such as Computer Engineering, with an optional short code. A program has a name and a level (associate, undergraduate, master's, doctoral, or certificate) and no separate code. A course is a subject in a semester: the name is required, and a course code is optional. CIU's Computer Engineering course list uses codes such as CMPE111 with a title. A class in this product is the teaching group, and its code, such as `cu111` or `st202`, is required. An academic year is a label such as `2026-2027`. A semester is Fall, Spring, or Summer. A building or room is a name, plus a location for a room. Demo rooms are examples, not real CIU rooms. Sources: [Faculties and Schools](https://ciu.edu.tr/en/about-us/faculties-and-schools), the [Computer Engineering department](https://eng.ciu.edu.tr/department/computer-engineering/), its [course list](https://bologna.ciu.edu.tr/en/programs/computer-engineering-undergraduate-17wetu0/courses), and the [academic calendar](https://ciu.edu.tr/en/study/academic-calendar).

The official attendance time is the UTC clock on the API server at the moment the RFID request is processed. The dashboard and CSV show that instant in the school timezone (`Asia/Nicosia` unless `SCHOOL_TIMEZONE` says otherwise). A browser clock or a device clock is not accepted.

This repository is a monorepo:

- `backend/` is a Python 3.14 FastAPI service. It owns records, RFID lookup, academic structure, attendance sessions, face enrollment and verification, the API, and reports. SQLite is the default database. The SQLAlchemy models are written so PostgreSQL can replace it through `DATABASE_URL`.
- `frontend/` is a Next.js App Router dashboard in JavaScript. It reads and writes only through the Python API. It does not have its own database.
- `docs/` is the contract for software and for the electronics team.

The electronics team owns the Arduino, RC522, ESP32 boards, LCD, LEDs, buzzer, and firmware. Sketches and the serial line live in [physical/README.md](physical/README.md). This software returns status codes. It does not drive GPIO. Physical integration is not complete and is not claimed as tested.

## Test with your computer camera

The connected path is **Local testing** (`/dev/simulate`). Open a session for a **class** and a **course**. The **room** is the place name on the class, and the device follows that class. The page then accepts an RFID card and uses the laptop camera. How to sign in, create the records, run a test, and what happens later with the Arduino and ESP32 boards is in [docs/testing-hub.md](docs/testing-hub.md).

Add `DEV_RFID_SIMULATION=true` to `backend/.env` yourself, then restart the API. Do not copy `.env.example` over an existing `.env`. If the flag is off, the page says to set it and restart. Production keeps the simulator at HTTP 404.

## How a mark is made

1. A teacher, or an administrator, opens one attendance session for a timetable lesson or, with a written reason, outside the timetable. Nobody is marked present by that action.
2. The node reads a card UID and sends it with its own `device_id` and a unique `event_id`. The development simulator can send the same body, but only when an administrator is signed in and `DEV_RFID_SIMULATION=true`. It does not use a device API key.
3. The server stamps the request with its own UTC time, normalizes the UID, and looks up one active card. An unknown card, an inactive card, or an inactive student returns `STUDENT_NOT_FOUND`.
4. The server then checks the device's room. There must be exactly one open session in that room, including a session opened manually, and the student must belong to that session's class and course. Otherwise the result is `NO_ACTIVE_SESSION`, `SESSION_CLOSED`, `STUDENT_NOT_ENROLLED`, `CLASSROOM_MISMATCH`, or `AMBIGUOUS_SESSION`. The course is never guessed. Editing the timetable does not move a session that is already open.
5. A passing scan opens a short verification session and returns `VERIFICATION_PENDING` plus a session id. The node, or the webcam page, submits one fresh image. The server compares it only with that student's templates.
6. A match creates one attendance row for that student and that session and returns `FACE_VERIFIED`. The row keeps the original RFID time, plus the later verification time and the time the row was saved. Anything else returns a failure code and creates no attendance.
7. A second successful check for the same student and the same session returns `ALREADY_MARKED`.

Staff can record manual attendance with a written reason. An administrator can correct a status, also with a written reason. Neither path rewrites the original RFID time or turns a failed face check into a verified one.

## Current status

Implemented and covered by automated tests: staff login, students with a department and optional program, faculties and schools, departments, programs, classes, courses, enrollments, lecturer assignments, timetables with overlap checks, a room name on each class, devices, RFID assignment history, attendance sessions, verification, image checks, session-scoped duplicate prevention, device-event idempotency, manual override and correction with an audit log, reports, CSV export, the dashboard, and a development RFID plus webcam page. Administrators can create, read, update, and delete those records. Delete removes the row when nothing else uses it. If a student, attendance, a verification session, or another kept record still uses it, delete returns HTTP 409 and the row stays; deactivate is a separate action. Lecturers cannot make these changes.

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
  scripts/           bootstrap admin, optional DEMO seed, download models, calibration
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
3. Sign in as an administrator. Create a class with a room name, a course, a device for that class, a student, and a card. Assign the student and the teacher. Open the lesson from **My classes**, then scan.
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

## Add a device

1. Sign in as an administrator.
2. Create a class with a room name, a course, and, if you want a weekly lesson, a timetable entry. The room is the place name on the class.
3. Create a device, choose that class, and set the camera capture URL the firmware actually serves.
4. Copy the API key when it is shown. It is stored only as a hash and is not shown again.
5. Program the node to follow [docs/device-communication-protocol.md](docs/device-communication-protocol.md).

An optional serial reader can feed the same RFID service. Set `RFID_SERIAL_ENABLED=true`, `RFID_SERIAL_PORT` (for example `COM3`), baud `115200`, and `RFID_SERIAL_DEVICE_ID` to a device that already exists. Each line is `RFID:<uid>` terminated by a newline. That path is unit-tested with a fake port. It has not been run against the Arduino.

## Development simulation setup

The page is **Local testing** at `/dev/simulate`. The navigation link is always shown. The scan API is `POST /api/v1/dev/rfid/simulate`. It uses the signed-in administrator and the same scan service as `POST /api/v1/device/rfid/scans`. It does not take a device API key and it rejects a student id. Attendance is created only by the existing face check, `POST /api/v1/verification/{session_id}/image`.

Do not overwrite `backend/.env`. If the flag is missing or false, the page says to add or change this line and restart:

```text
DEV_RFID_SIMULATION=true
```

Production ignores the flag and the route stays HTTP 404.

1. In `backend/.env`, set `DEV_RFID_SIMULATION=true` only on this machine. Leave `ENVIRONMENT=development`.
2. Restart the API (`Ctrl+C`, then `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` from `backend` with the virtual environment active).
3. Sign in at <http://127.0.0.1:3000/login>.
4. Register a student on **Students** (`/students`): **Add student**, choose a **Department** and, if you have one, a **Program**, then **Save**. The form does not ask for a class. Class codes such as `cu111` are assigned later.
5. Open that student's page (`/students/{id}`). Under **Department and program**, an administrator can change the record. Under **Face enrollment**, choose a JPEG or PNG, confirm the consent checkbox, and press **Enroll**. Without a template the later face check cannot succeed.
6. On **RFID cards** (`/rfid`), select that student, enter the card UID, and press the assign button. **Edit** can move the card to another student or mark it inactive.
7. On **Academics** (`/academics`), add a faculty or school by name, a department by name, a program with its level, a **Class** (code such as `st202` or `cu111`, a name, and a room such as `Lab 2`), and a course by name. Codes on the faculty, department, and course are optional. The room is a place name on the class. Under **Assignments**, add the student to the class, then enroll them in the course. The student must belong to the class before enrollment. Each list can edit or delete a row. If delete is refused, the message says to deactivate instead.
8. On **Settings** (`/settings`), under **Staff account**, create a lecturer. Back on **Academics**, use **Assign lecturer** for that class and course. A lecturer cannot delete a department or any other faculty record.
9. On **Devices** (`/devices`), **Create device** and choose that class. Leave the camera capture URL empty unless you have confirmed the firmware URL. Copy the API key when it is shown if a physical node needs it. The simulator does not use the key. You can also choose the device on the class form in Academics.
10. On **Academics**, **Add timetable entry** for the course, class, and lecturer when you want a weekly lesson. The room follows the class. A manual test does not require that row.
11. Open **Local testing** (`/dev/simulate`). Choose the class and the course, and the date, write a reason, and press **Open manual session**. The page shows the open session, the class code, the course, the room, and the device in that room. Opening the session does not mark anyone present. **My classes** (`/teaching`) can open the same kind of session; **Continue this session on Local testing** returns to the scan.
12. On that page, select the device in the room and the card, or type the UID. Press **Simulate RFID scan**. The student name is the one the server derived from the card. When the result is waiting for a picture, the laptop camera opens by itself about 3 seconds later. Allow the prompt and face the camera. The page counts down from 3 and uploads one JPEG with the verification session id. Attendance is saved only when the result says it matches and `attendance_created` is true. A mismatch says it does not match and saves nothing.

The camera works on `http://localhost` or `http://127.0.0.1`, and on HTTPS. Another `http` host is blocked by the browser. Closing the panel or leaving the page stops the camera tracks. If the browser denies the camera, or no camera is present, the page says so. If the API is down, the page says: "The server could not be reached. Check that the API is running, then try again."

## DEMO seed

`python -m app.scripts.seed_demo` inserts fictional DEMO rows for local development. It is not run by the API, the tests, or startup. It refuses when `ENVIRONMENT=production`. It matches existing rows on student number, course code, device id, card UID, email, and the other DEMO codes. A second run does not insert duplicates and does not change an existing password.

`python -m app.scripts.bootstrap_admin` is the real administrator path. The seed does not reset that password. A demo administrator (`demo.admin@demo.school.example`) is created only when that email is missing and `DEMO_ADMIN_PASSWORD` is set to at least 12 characters. DEMO lecturers are created only when `DEMO_LECTURER_PASSWORD` is set the same way. If those variables are unset, the script still inserts units, departments, programs, the academic year, the semester, courses, students, enrollments, the building `DEMO North Hall`, `DEMO Room A`, the device `DEMO-NODE-A`, and RFID cards. It skips logins and the timetable, and it does not invent a password. It never prints a password or a device API key.

From `backend`, with the virtual environment active:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m alembic upgrade head
$env:DEMO_ADMIN_PASSWORD = Read-Host "DEMO administrator password"
$env:DEMO_LECTURER_PASSWORD = Read-Host "DEMO lecturer password"
python -m app.scripts.seed_demo
python -m app.scripts.seed_demo
```

The second command should report every DEMO row as unchanged. You can instead add `DEMO_ADMIN_PASSWORD=` and `DEMO_LECTURER_PASSWORD=` to `backend/.env` yourself. Do not commit that file, and do not copy `.env.example` over an existing `.env`.

Sample cards are `DEAD100A01`, `DEAD200B02`, and `DEAD300C03` for students `DEMO-S100`, `DEMO-S200`, and `DEMO-S300`. UIDs are hexadecimal, which is what the RFID field accepts. Names such as `DEMO North Hall` and `DEMO Room A` are fictional. They are not CIU rooms. The seed does not open an attendance session and does not enroll a face. Enroll a face on the student page before expecting `FACE_VERIFIED`. Rotate the device key on **Devices** if firmware needs the secret; the seed does not print it.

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
| Local testing says to enable the simulator | Set `DEV_RFID_SIMULATION=true` in `backend/.env` and restart the API. If `ENVIRONMENT=production`, it stays off |
| Camera permission denied or no camera | Allow the site camera, use localhost or HTTPS, and close other apps that hold the camera. The server will still reject a bad image with `CAMERA_ERROR`, `NO_FACE_DETECTED`, or `MULTIPLE_FACES_DETECTED` |
| Hardware does not respond | This software does not open the Arduino or the ESP32 by itself. Follow the hardware document. A missing capture URL returns `CAMERA_ERROR` |

Do not paste real secrets into issues, screenshots, or chat.

## Further reading

- [docs/architecture.md](docs/architecture.md)
- [docs/api-contract.md](docs/api-contract.md)
- [docs/device-communication-protocol.md](docs/device-communication-protocol.md)
- [docs/testing-hub.md](docs/testing-hub.md)
- [physical/README.md](physical/README.md)
- [docs/hardware-integration.md](docs/hardware-integration.md)
- [docs/face-recognition.md](docs/face-recognition.md)
- [docs/privacy-and-security.md](docs/privacy-and-security.md)
- [docs/testing-plan.md](docs/testing-plan.md)
- [docs/implementation-report.md](docs/implementation-report.md)


## Verification, demo data and diagnostics

```bash
cd backend && python -m pytest                       # backend suite
cd backend && python -m tools.run_scenarios          # ten scenarios on a throw-away DB (simulated recognition)
cd backend && python -m app.demo init                # isolated demo database; `status`, `reset --yes`
cd backend && python -m app.scripts.backup_db backup # online SQLite backup
cd frontend && node e2e/run.mjs                      # Playwright browser tests (see docs/final-testing-guide.md)
```

The laptop simulator now uses the same device routes as the hardware. Admin page **System diagnostics** shows database, migration, index, recognizer and device health. Read `docs/final-system-audit.md`, `docs/database-integrity.md`, `docs/final-testing-guide.md`, `docs/production-readiness.md` and `physical/README.md`. Hardware sketches are not compiled or run on boards.

## Production and verification additions

- **Before upgrading a real database:** `python -m app.scripts.backup_db backup`, `python -m app.scripts.integrity_report`, `python -m app.scripts.backup_db rehearse`. See `docs/database-integrity.md`.
- **Locations page** (administrator): University → Campus → Building → Floor → Room; devices are assigned to a room.
- **Real face recognition:** `python -m app.scripts.download_models models`; real tests and the FAR/FRR tool are in `docs/face-recognition.md`. Accuracy is unmeasured and there is no liveness protection.
- **HTTPS, backups, PostgreSQL, restore:** `docs/production-readiness.md`, `deploy/`.
- **Biometric retention:** `python -m app.scripts.biometric_retention --inactive-days N [--apply]`.
- **Run the suite on PostgreSQL:** `TEST_DATABASE_URL=postgresql+psycopg://… python -m pytest` (throw-away database only).

## Physical log, source separation and board readiness

- **Physical log** (sidebar, `/physical`): every tap from a real board, with the time, device, card UID and the student name. A card that is not assigned to an active student is shown as **Unknown card** together with its UID, so you can copy it and assign it under Students > RFID card. The page refreshes every 5 seconds (pause it with the button). Simulator taps never appear there.
- **Attendance** has four tabs: Physical device (default), Simulation, Manual and All. Each row carries its source. The API accepts `source=physical|simulation|manual` on `GET /api/v1/attendance`.
- **Is the board ready?** The Physical log page shows, per physical device: registered, assigned to a room and class, board heartbeat (sent by the ESP32 every 30 s), device calls accepted, a lesson open for the room, and the camera. The server cannot see the camera directly: it is marked proven only after a photo has reached the server, so the first real tap with an open lesson proves it.
- API: `GET /api/v1/physical/scans` (`source`, `device_id`, `known`, `on_date`, paging), `GET /api/v1/physical/summary`, `GET /api/v1/physical/readiness`. No database migration is needed: the log is built from device events, the scan audit rows and verification sessions the device flow already writes. Scans recorded before this version show their UID only if the audit row exists.
- **Lesson monitor, "Not marked yet":** under the scans table, the students enrolled in the lesson's class and course who have no present record yet, with why (no card, no enrolled face, or the last failed result). `GET /api/v1/attendance-sessions/{id}/activity` now also returns `roster` (`expected`, `marked`, `not_marked`). A record corrected to *absent* counts as not marked.
- **Arduino and ESP32 shown separately.** Each physical device card has a signal path (Arduino, ESP32, Server), a "What to do now" line, and one panel per board. The server only talks to the ESP32, so the Arduino is judged from what the ESP32 reports. The Arduino sends `HB` over the two wires every 3 s, the ESP32 answers `HB:<wifi><server><camera>` (1 ok, 0 failed, - unknown) and includes `reader_link_age_s`, `camera_ready`, `wifi_rssi`, `uptime_s` and `fw` in its 30 s heartbeat body. All fields are optional: firmware that sends no body still works, and the Arduino panel then says "not reported". The last report is stored as one small row per device in `app_settings` (no migration).
- **On the Arduino LCD** (4-row display) rows 3 and 4 show `ESP32:OK WiFi:OK` and `Server:OK Camera:OK`; `NO` means failed and `--` unknown. The same line is printed in the Serial Monitor as `Status: ...`. With `BENCH_FAKE_ESP32 1` it shows `BENCH MODE`.
- Both programs must be uploaded again for this to work: `physical/uno_reader` (Arduino IDE) and one ESP32 folder, `physical/esp32_arduino_ide` (Arduino IDE) or `physical/esp32_platformio` (VS Code + PlatformIO). Compiled only (Uno 43 %, ESP32-S3 29 %); not run on real boards.
- **Physical setup page** (sidebar, Setup): the guided path from an empty desk to a working board. Wiring diagram and table (Arduino D3 > converter > ESP32 GPIO 1 and back), both ESP32 upload options with the exact settings, `config.h` lines already carrying your device id and the laptop address, and a live "You are here" step. The Devices key window now also shows the four `config.h` lines to paste. The Physical log device card has **Open a lesson now / Close lesson**. `GET /api/v1/physical/setup-info` (admin) returns the laptop address and whether the server answers on it; the firewall is not tested.
- `physical/tools/fake_board.py` tests the server side with the real device key and no hardware.
- Video guide (3.5 min, narrated): `docs/physical-setup-guide.mp4`. Folder layout, device and key, config.h, wiring, both upload options, power-on, open a lesson. It is an illustration with real dashboard screenshots, not footage of real boards.

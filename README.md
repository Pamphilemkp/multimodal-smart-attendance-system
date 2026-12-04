# Multimodal Smart Attendance System

A school attendance desk where an RFID card identifies one student and a camera checks that student's own enrolled face template. Attendance is stored only when both checks succeed. A failed check does not create a row.

This repository is a monorepo:

- `backend/` is a Python 3.14 FastAPI service. It owns records, RFID lookup, face enrollment and verification, attendance, the API, and reports. SQLite is the default database. The SQLAlchemy models are written so PostgreSQL can replace it through `DATABASE_URL`.
- `frontend/` is a Next.js App Router dashboard in JavaScript. It reads and writes only through the Python API. It does not have its own database.
- `docs/` is the contract for software and for the electronics team.

The electronics team owns the Arduino, RC522, ESP32 boards, LCD, LEDs, buzzer, and firmware. This software returns status codes. It does not drive GPIO, and physical integration is not complete.

## How a mark is made

1. The node reads a card UID and sends it with its own `device_id` and a unique `event_id`.
2. The server normalizes the UID, looks up one active card, and opens a short verification session. An unknown card, an inactive card, or an inactive student returns `STUDENT_NOT_FOUND` and creates no attendance.
3. The node shows the returned `display_message` and then submits one fresh camera image, or asks the server to fetch the node's configured capture URL after a delay.
4. The server requires exactly one face of acceptable size and compares it only with that student's templates. It does not search the rest of the school.
5. A match inside an open session creates one attendance row and returns `FACE_VERIFIED`. Anything else returns a failure code and creates no attendance. A second successful check for the same student, classroom, and school-local date returns `ALREADY_MARKED`.

Staff can record manual attendance with a written reason. That path writes an audit log. It does not rewrite a failed face check into a verified one.

## Layout

```text
backend/app/
  api/v1/            HTTP routes
  core/              settings, passwords, tokens, result codes
  db/                SQLAlchemy session and Alembic migrations
  models/            tables
  schemas/           request and response models
  services/          attendance decisions and catalog operations
  recognition/       OpenCV YuNet + SFace adapter
  devices/           HTTP/USB camera and optional serial RFID reader
  scripts/           bootstrap admin, download models, calibration
  tests/             pytest, temporary SQLite, injected recognition adapter
frontend/            Next.js dashboard
docs/                architecture, API, hardware, protocol, privacy, tests
```

## Prerequisites

- Python 3.14. The developer machine uses 3.14.7. This repository was installed and tested with CPython 3.14.10.
- Node.js 22 for the dashboard. Node 20 or newer is enough to run Next.js 16 locally.
- A Windows developer uses PowerShell. The commands below are written for that shell. On Linux or macOS, activate the virtual environment with `source .venv/bin/activate` and export variables with `export NAME=value`.

## Windows PowerShell setup

From the repository root:

```powershell
cd backend
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Generate three secrets and paste them into `backend\.env`. `SECRET_KEY` and `JWT_SECRET` must be different. `FACE_EMBEDDING_KEY` must be a Fernet key. There is no default administrator password.

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Create the database, the first administrator, and the recognition models:

```powershell
python -m alembic upgrade head
$env:ADMIN_EMAIL = "admin@school.example"
$env:ADMIN_FULL_NAME = "School Administrator"
$env:ADMIN_PASSWORD = Read-Host "Administrator password"
python -m app.scripts.bootstrap_admin
python -m app.scripts.download_models
```

`bootstrap_admin` reads the password from `ADMIN_PASSWORD` or, in an interactive terminal, from a prompt. If that email already exists, the script leaves the password unchanged.

Start the API:

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Interactive API docs are at <http://127.0.0.1:8000/docs>. The OpenAPI document is at <http://127.0.0.1:8000/openapi.json>.

In a second terminal, start the dashboard:

```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

Open <http://127.0.0.1:3000>. The browser talks only to Next.js. Next.js proxies `/api` to `API_PROXY_TARGET` (default `http://127.0.0.1:8000`) so the session cookies stay on one origin.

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

GitHub Actions runs the same backend tests on Python 3.14 and the frontend lint and build on Node 22. See [docs/testing-plan.md](docs/testing-plan.md).

## Add a classroom node

1. Sign in as an administrator.
2. Create a classroom.
3. Create a device, assign the classroom, and set the camera capture URL the firmware actually serves. The field is per device. Do not assume `/capture` until that firmware has been verified.
4. Copy the API key when it is shown. It is stored only as a hash and is not shown again. Rotating the key invalidates the previous secret.
5. Program the node to follow [docs/device-communication-protocol.md](docs/device-communication-protocol.md).

An optional serial reader can feed the same RFID service. Set `RFID_SERIAL_ENABLED=true`, `RFID_SERIAL_PORT` (for example `COM3`), baud `115200`, and `RFID_SERIAL_DEVICE_ID` to a device that already exists. Each line is `RFID:<uid>` terminated by a newline. That path is implemented and unit-tested with a fake port. It has not been run against the Arduino.

## What is implemented, and what is waiting on hardware

Implemented and covered by automated tests: staff login, students, classrooms, devices, RFID assignment, verification sessions, image checks, attendance, duplicate prevention, device-event idempotency, manual override with an audit log, reports, and the dashboard.

Waiting on hardware, and not claimed as done:

- RC522 reads on the Arduino, including whether the Uno's 5 V signal pins are safe for the 3.3 V MFRC522.
- The ESP32-CAM upload. A CameraWebServer build on core 2.0.11 hit a boot-mode error. That is a hardware/boot issue. This application does not try to work around it.
- The proposed ESP32-CAM to ESP32-WROOM UART wiring. The WROOM's final role and pins are unconfirmed.
- The capture URL, LCD text, LED, and buzzer behavior on the real node.
- A threshold chosen from genuine and non-match photos of this school's students. The configured cosine threshold `0.363` is the OpenCV Zoo sample starting point. It is not a measured accuracy.

## Further reading

- [docs/architecture.md](docs/architecture.md)
- [docs/api-contract.md](docs/api-contract.md)
- [docs/device-communication-protocol.md](docs/device-communication-protocol.md)
- [docs/hardware-integration.md](docs/hardware-integration.md)
- [docs/face-recognition.md](docs/face-recognition.md)
- [docs/privacy-and-security.md](docs/privacy-and-security.md)
- [docs/testing-plan.md](docs/testing-plan.md)
- [docs/implementation-report.md](docs/implementation-report.md)

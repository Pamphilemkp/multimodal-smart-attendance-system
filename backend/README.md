# Backend

FastAPI service for the Multimodal Smart Attendance System. The root [README](../README.md) has the full Windows PowerShell setup. This file is the short map of the Python package.

## Run

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m alembic upgrade head
python -m app.scripts.bootstrap_admin
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`ENVIRONMENT=test` is set by pytest and ignores `backend/.env`, so local secrets are not used by the test suite. Tests use a temporary SQLite file and a scripted recognition adapter that lives only under `tests/`.

## Migrations

Alembic scripts are in `app/db/migrations`. `0001_initial` creates the original tables. `0002_academic` adds classes, courses, timetables, attendance sessions, and the official RFID timestamp columns. `0003_structure` adds campus buildings, academic units (faculties and schools), departments, programs, academic years, and semesters, and nullable links from rooms, courses, and classes. `0004_ciu` adds nullable `unit_kind`, `degree_level`, `term`, and student `department_id` / `program_id` columns. All four are forward-only additions. Existing rows stay. A class code such as `cu111` or `st202` is a teaching group, not a department.

Optional local sample data, only when `ENVIRONMENT` is not `production`:

```powershell
$env:DEMO_ADMIN_PASSWORD = Read-Host "DEMO administrator password"
$env:DEMO_LECTURER_PASSWORD = Read-Host "DEMO lecturer password"
python -m app.scripts.seed_demo
```

Leave the variables unset to skip demo logins. The script does not print those passwords, does not reset an existing password, and does not replace `bootstrap_admin`.

```powershell
python -m alembic upgrade head
python -m alembic current
```

SQLite is created at `data/attendance.db` when `DATABASE_URL=sqlite:///./data/attendance.db`. That file is gitignored. A later PostgreSQL deployment changes `DATABASE_URL` and generates a new migration if the dialect needs it. The models do not use SQLite-only column types.

## Recognition models

Model files are downloaded from the OpenCV Zoo into `models/` and are gitignored:

```powershell
python -m app.scripts.download_models
```

Without those files the adapter reports that it needs configuration and refuses to verify. It does not return a match.

## Serial RFID

`app.devices.serial_rfid` reads newline-terminated `RFID:<uid>` lines at 115200 baud and calls the same scan service as the Wi-Fi endpoint. Enable it with the `RFID_SERIAL_*` variables in `.env.example`. Physical wiring is documented in [docs/hardware-integration.md](../docs/hardware-integration.md) and is not complete.

# Practical validation guide (Windows PowerShell)

Everything below is **copy-paste**. Nothing here applies a migration, deletes data or overwrites an environment file unless a step says so in bold and you run it yourself. The application never migrates the database on startup.

Honest scope: these commands were written from the repository and its tests, which were run on Linux (Python 3.13 in the build environment; the README names Python 3.14). **The PowerShell commands themselves were not executed on Windows by the author.** If one fails, send the first error line.

Terms: `REPO` = the folder you cloned, for example `C:\Users\you\multimodal-smart-attendance-system`.

---

## 1. Start everything

### 1.1 One-time setup (skip what already exists)

```powershell
cd REPO\backend
py -3.14 -m venv .venv                      # skip if .venv exists
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }   # NEVER overwrites an existing .env
```

If `backend\.env` already exists, leave it alone. Make sure it contains `DEV_RFID_SIMULATION=true` (add the line yourself; do not paste `.env.example` over it) and, for a normal install, `ENVIRONMENT=development`.

### 1.2 Backend (terminal 1)

```powershell
cd REPO\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

If the API complains about a missing column or table, **your database is behind this code**. Do not delete it. Go to section 2, then run the migration yourself.

First install only (empty database): `python -m alembic upgrade head`, then create the administrator with `$env:ADMIN_EMAIL="you@school.example"; python -m app.scripts.bootstrap_admin` (it prompts for the password, 12 characters minimum).

### 1.3 Frontend (terminal 2)

```powershell
cd REPO\frontend
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }   # never overwrites
npm install
npm run dev
```

Open <http://127.0.0.1:3000> and sign in.

### 1.4 Simulator and diagnostics

- Simulator: <http://127.0.0.1:3000/dev/simulate> (menu: **Local testing**). Administrator only, simulation devices only, never in production.
- System diagnostics: <http://127.0.0.1:3000/diagnostics> (menu: **System diagnostics**, administrator). A line reads OK only when its check passed. "Physical terminals: WARN" is correct until a real board has sent a heartbeat.
- Quick health without signing in: <http://127.0.0.1:8000/api/v1/health> and <http://127.0.0.1:8000/api/v1/ready> (the second reports whether the recognizer is operational).
- Read-only data check from the command line: `python -m app.scripts.integrity_report` (from `backend`, venv active).

Stop each program with Ctrl+C.

---

## 2. Back up and rehearse a migration against your real database

Goal: prove the migration works on a **copy** before you touch the original. The original changes only at step 7, and only because you run it.

```powershell
cd REPO\backend
.\.venv\Scripts\Activate.ps1
# 1. Where is the real database?
Select-String -Path .env -Pattern '^DATABASE_URL'     # default when absent: sqlite:///./data/attendance.db  ->  backend\data\attendance.db
# 2. Stop the API (Ctrl+C in terminal 1). A stopped API is not required for these read-only steps but avoids surprises.
# 3. Consistent backup (SQLite online-backup API; never overwrites; integrity-checked)
python -m app.scripts.backup_db backup
#    -> prints the file, normally backend\data\backups\attendance-<time>.db
# 4. Verify that backup independently
python -m app.scripts.backup_db verify .\data\backups\attendance-<time>.db
#    expect: integrity_check=ok foreign_key_problems=0
# 5. Read-only report of anything that would block the new unique indexes
python -m app.scripts.integrity_report
#    exit code 1 = something needs cleaning; it lists student numbers / e-mails / row ids only
# 6. Rehearsal: copies the database to a temp folder and runs "alembic upgrade head" ON THE COPY
python -m app.scripts.backup_db rehearse
```

Read the rehearsal output:

- `[0008] created ...` / `[0009] created ...` / revision lines: good.
- `SKIPPED uq_students_email_lower` (or `uq_students_number_upper`): your data has duplicates (for example `Ann@x.com` and `ann@x.com`). Nothing was changed or deleted. Fix them by hand on the student pages using the report from step 5 (decision guide: `docs/database-integrity.md`), then repeat steps 3-6.
- `Foreign-key problems: 0` and **row counts** that match what you expect (users, students, rfid_cards, attendance_records, face_templates).
- The original is untouched; confirm with `python -m alembic current` (still the old revision).
- The rehearsal copy stays in `%TEMP%\migration-rehearsal-*`; delete it yourself when you are done. It contains your data.

When, and only when, the rehearsal looks right:

```powershell
# 7. THE ONLY STEP THAT CHANGES YOUR REAL DATABASE. Run it yourself, with the API stopped.
python -m alembic upgrade head
python -m alembic current           # expect: 0010_locations (head)
python -m app.scripts.integrity_report
```

Then start the API and open System diagnostics: **Migrations** and **Database indexes** should be OK.

If something is wrong after step 7, stop the API and restore the backup. Restore keeps the broken file aside:

```powershell
python -m app.scripts.backup_db restore .\data\backups\attendance-<time>.db --confirm-overwrite
```

Do not use `alembic downgrade` on SQLite as a rollback; the backup is the rollback.

---

## 3. Demo data and a full laptop simulation

The demo dataset lives in a **separate file** (`backend\data\demo.db`), never in your real database. `reset` can only delete a file that carries the demo marker.

```powershell
cd REPO\backend
.\.venv\Scripts\Activate.ps1
python -m app.demo init       # safe to run twice: the second run creates nothing new and keeps passwords
python -m app.demo status
Get-Content .\data\demo-credentials.txt      # fictional logins, written once; fine to delete with the demo
```

Demo contents: faculties/departments/programs, 12 students `DEMO-2601`..`DEMO-2612` (cards `DE000001`..`DE00000C`), 3 lecturers, rooms, classes (`DEMO-CE-1A` with courses `DEMO-CMPE111`/`DEMO-CMPE211`), three simulation devices (`DEMO-SIM-A101`..) and one physical placeholder. **No face templates and no attendance.**

Run the API against the demo file **in its own window** (your `.env` is untouched; the variable lasts only for that window):

```powershell
cd REPO\backend
.\.venv\Scripts\Activate.ps1
$env:DATABASE_URL = "sqlite:///./data/demo.db"
$env:DEV_RFID_SIMULATION = "true"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Do not run `python -m app.demo ...` in that window (it refuses when both URLs match). **Never run `python -m app.scripts.seed_demo` against a real database**; it inserts DEMO rows into whatever database is configured.

Reset only the demo data (stop the API first; Windows cannot delete an open SQLite file):

```powershell
# in a window where DATABASE_URL is NOT set to the demo file
python -m app.demo reset --yes
```

### Do the whole thing in the UI (demo or your own data)

Sign in as an administrator (demo: the email and password in `demo-credentials.txt`).

1. **Students** → **Add student** (number, name, optional e-mail). Edit with the row's edit action. A duplicate number or e-mail, ignoring case, is refused with a message.
2. **Academics** → Courses, Classes (a class has a code and a room name), then **Assignments**: add the student to the class, then enroll the student in the course for that class. Moving a student to another section is **Transfer** on the enrollment (history is kept).
3. **RFID cards** (or the student's page) → assign the card UID to the student. One active card per student; replacing keeps the old one as history.
4. **Devices** → add a device: Device id, Name, Class, **Mode = Simulation device (laptop hub)**, leave the camera URL empty. A **Physical device** shows its key once; copy it only for a real board.
5. Student's page → **Face enrollment**: choose a JPEG/PNG of the consenting person, tick the consent box, **Save face**. Needs the real models (section 4). A small encrypted preview is kept and shown on the student page; it is not used for matching.
6. **Local testing**: a timetable lesson opens by itself while its slot runs; otherwise press **Lessons…** and open a **manual session** (class, course, reason of at least 8 characters). Pick the simulation device, then **drag a card from the Card wallet onto the reader** (or click it and press **Tap selected card**) (demo: `DE000001`, John Banda, device `DEMO-SIM-A101`, class `DEMO-CE-1A`, course `DEMO-CMPE111`). About 3 seconds later the camera opens by itself (allow the browser prompt), counts 3-2-1 and verifies on its own. A banner states the outcome and the reason, for example "Student not enrolled" or "Face does not match". If the camera fails, press **Try again**.
7. Expected: `FACE_VERIFIED` and attendance recorded for the right face; a different face gives `FACE_MISMATCH`; a second scan gives `ALREADY_MARKED`; an unenrolled or unknown card is rejected; after you end the session `SESSION_CLOSED`. Check **Attendance** and **System diagnostics → recent attempts**. The simulation device is never shown as online.

Optional: **Locations** (administrator) to build University → Campus → Building → Floor → Room. Existing rooms keep working without it.

---

## 4. Real face-recognition models and consenting participants

### 4.1 Install and verify the models

```powershell
cd REPO\backend
.\.venv\Scripts\Activate.ps1
python -m app.scripts.download_models models
Get-FileHash .\models\*.onnx -Algorithm SHA256 | Select-Object Hash, Path
```

Expected hashes (the script also checks them):

```text
8F2383E4DD3CFBB4553EA8718107FC0423210DC964F9F4280604804ED2552FA4  face_detection_yunet_2023mar.onnx   (232,589 bytes)
0BA9FBFA01B5270C96627C4EF784DA859931E02F04419C829E83484087C34E79  face_recognition_sface_2021dec.onnx (38,696,353 bytes)
```

Then, with the API running, <http://127.0.0.1:8000/api/v1/ready> must show `"recognition_operational": true`, and System diagnostics must say the models are loaded. In the build environment both files downloaded, matched, and loaded.

### 4.2 Smoke test of the real recognizer on photos you provide

Put two photos in a folder: `person_a.jpg` (one clear frontal face, at least about 150 px) and `person_b.jpg` (a different person). Use consenting people only.

```powershell
$env:REAL_FACE_FIXTURES = "C:\path\to\that\folder"
python -m pytest tests\test_real_recognition.py -s -p no:warnings
```

These tests prove the real pipeline loads, enrolls, rejects bad input and keeps two people apart on those photos. **They do not measure accuracy.** If the variable is unset they are skipped, and a skip proves nothing.

### 4.3 Enrolling and testing consenting participants (procedure)

1. Written consent first: purpose (attendance verification only), how long the template is kept, that a small encrypted preview of the photo is kept on the student page, and that they can withdraw. You, not the software, decide the wording and retention period.
2. Enroll: student page → Face enrollment → tick consent → Enroll. One clear frontal photo, face at least 50 px, good light, one person in frame.
3. Genuine test: simulator, their own card, their own face, 5 attempts on different days and lighting. Record `FACE_VERIFIED` vs not.
4. Impostor test (needs a second consenting person): scan person A's card with person B's face. Expected `FACE_MISMATCH` and **no** attendance row.
5. Missing-template test: scan a card for a student with no enrollment: `NO_FACE_TEMPLATE`.
6. Withdrawal: student page → **Delete enrollment** (deletes templates, revokes consent, keeps attendance history).
7. Measure rates properly with `python -m tools.eval_recognition PHOTO_DIR` (folders `PHOTO_DIR\<person>\N.jpg`, 5+ photos per person, 30+ people): see `docs/face-recognition.md`. **Do not change `SFACE_COSINE_THRESHOLD` to make results look better.** Delete the photo folder when finished.
8. Retention later: `python -m app.scripts.biometric_retention --inactive-days N` is a dry run; add `--apply` only after the school sets N.

A normal face match does **not** stop a photo or screen. Do not describe the system as spoof-proof.

---

## 5. "Ten scenarios, eleven results"

Not an error. The ten required scenarios are: success, unknown card, inactive card, unenrolled, wrong face, missing face template, duplicate, concurrent, closed session, device unavailable. The runner prints one extra check for scenario 1, labelled **1b**, which repeats the success through the **simulator route** to prove it reaches the same backend decision. So `Summary: 11 PASS` means 10 scenarios + 1b. The runner now prints that sentence under the summary. Command (from `backend`): `python -m tools.run_scenarios`. It labels itself SIMULATED RECOGNITION; it is not evidence of face accuracy.

---

## 6. Compile the firmware with Arduino CLI (optional check)

Install Arduino CLI from the official page (<https://docs.arduino.cc/arduino-cli/installation/>). The firmware is in [`physical/`](../physical/README.md). Summary:

| Source | Board | FQBN | Libraries |
| --- | --- | --- | --- |
| `physical/uno_reader` | Arduino Uno | `arduino:avr:uno` | `MFRC522`, `LiquidCrystal I2C` |
| `physical/link_test/uno_link_test` | Arduino Uno | `arduino:avr:uno` | none |
| `physical/esp32_platformio/src/main.cpp` (with `include/`) | ESP32-S3 | `esp32:esp32:esp32s3:PartitionScheme=huge_app` | none |

The normal way to build the ESP32 program is PlatformIO (`physical/esp32_platformio/platformio.ini`). For an Arduino CLI check, copy `main.cpp`, `config.example.h` (as `config.h`) and `camera_pins.h` into one folder with an empty `.ino`, and install `esp32:esp32@2.0.17` (the version PlatformIO pins). A successful compile means *"the code builds for that board and fits in memory"*. It does **not** mean the wiring, serial protocol, Wi-Fi, TLS, camera or reader work: those are physical tests (section 7). The firmware compiled in the author's checks; it has not been run on a board.

---

## 7. Checklist: laptop simulation → physical Arduino / ESP32

Do these in order. Stop and report at the first failure.

**A. Software gate (laptop, no boards)**
- [ ] Real database backed up, rehearsed, migrated by you; diagnostics green except "Physical terminals".
- [ ] Models installed and `ready` shows `recognition_operational: true`.
- [ ] Section 3 simulation passes with a real consenting face (match, mismatch, duplicate, closed session).
- [ ] You decided the cosine threshold from measured data, or accepted that it is the uncalibrated 0.363 default for a pilot only.

**B. Compile (any machine with internet)**
- [ ] Three sketches compile with the commands above; core version recorded.

**C. Bench, one board at a time, powered from USB, nothing mounted**
- [ ] Confirm each pin in `physical/README.md` marked TO BE CONFIRMED against the real board and wiring; correct the constants, not the docs.
- [ ] Voltage: MFRC522 on 3.3 V only; a divider or level shifter on every Uno TX → ESP32 RX line; common ground; ESP32-CAM on a supply that can deliver its peak current.
- [ ] Reader: tap a card, serial monitor shows `SCAN <id> <UID>` repeating until `ACK`.
- [ ] Camera: `SNAP` returns `JPEG n`, bytes, `END`. Note the boot-log noise after reset.
- [ ] Controller on the bench network with `ALLOW_INSECURE_HTTP 1` and `http://<laptop-ip>:8000`: dashboard **Devices** shows a recent heartbeat after creating the device as **Physical device** (key copied once into `config.h`; `config.h` stays out of Git).
- [ ] One full attendance: known card + enrolled face → green lamp and success beep only on `FACE_VERIFIED` with a saved row; wrong face, unknown card, cover the camera, unplug Wi-Fi mid-scan (same `event_id` retried, at most one row).

**D. HTTPS**
- [ ] Reverse proxy with a certificate the board can validate (`deploy/Caddyfile.example`); CA pasted into `ROOT_CA_PEM`; `ALLOW_INSECURE_HTTP` removed; clock set via NTP.
- [ ] Wrong CA / expired certificate / wrong clock → red blink, nothing sent over http.
- [ ] Free heap during a TLS upload of a full frame; reduce the frame size if the board resets.

**E. Classroom pilot**
- [ ] One room, one device, one lecturer, consenting students only, supervised door (a photo of a face is not blocked).
- [ ] Backups scheduled with an off-host copy (`deploy/backup.sh`); restore rehearsed once.
- [ ] Policy decided by the school: consent wording, retention period, who can enroll.

Anything not ticked is **not verified**.

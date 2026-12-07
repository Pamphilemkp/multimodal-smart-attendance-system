# Final testing guide

## Automated suites

| Suite | Command | Notes |
| --- | --- | --- |
| Backend (SQLite) | `cd backend && python -m pytest` | per-test SQLite file |
| Backend (PostgreSQL) | `TEST_DATABASE_URL=postgresql+psycopg://user@host/throwaway python -m pytest` | the tests DROP and recreate tables in that database: use a throw-away one |
| Real recognizer tests | `REAL_FACE_FIXTURES=<dir with person_a.jpg, person_b.jpg> python -m pytest tests/test_real_recognition.py -s` | needs the ONNX models; **skipped otherwise** |
| Frontend | `cd frontend && npm ci && npm run lint && npm test && npm run build` | |
| Browser e2e (Playwright, Chromium, fake camera device) | `cd frontend && PYTHON=<venv>/bin/python PLAYWRIGHT_MODULE=<path>/playwright node e2e/run.mjs` | builds into `.next-e2e`, removes it afterwards |
| Ten scenarios | `cd backend && python -m tools.run_scenarios [--json out.json]` | simulated recognition. It prints **11 lines**: the 10 required scenarios plus a second check for scenario 1, labelled `1b` (success repeated through the simulator route). Result: 11 PASS = 10 scenarios + 1b. |
| Recognition evaluation | `python -m tools.eval_recognition PHOTO_DIR` | real models, real consented photos |

All automated runs use throw-away databases; none touches `backend/data/attendance.db`.

## Mocked vs real recognition

Everything except `tests/test_real_recognition.py` and `tools/eval_recognition.py` uses the scripted recognizer and proves **wiring, not face recognition**. The browser tests use Chromium's fake camera device and the scripted recognizer. A real webcam in a real browser has not been run.

## Demo data

`python -m app.demo init|status|reset --yes` uses a separate database (`DEMO_DATABASE_URL`), is idempotent, never touches the real file, and writes credentials (mode 0600) to `backend/data/demo-credentials.txt` (override with `DEMO_CREDENTIALS_FILE`).

## Manual test with the simulator

Run the API on the demo database, sign in as the demo administrator, enrol a face (needs the real models), open a session on **Local testing** and scan. The simulator goes through the same `/api/v1/device/...` routes as a board, accepted only for simulation devices and never in production.

## Hardware

Compile and bench steps are in `hardware/README.md`. Nothing has been compiled or run on a board.

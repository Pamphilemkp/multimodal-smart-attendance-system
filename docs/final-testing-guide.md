# Final testing guide

## Automated suites

| Suite | Command (from repo root) | Last result |
| --- | --- | --- |
| Backend | `cd backend && python -m pytest` | 122 passed, 1 skipped (the skip needs the OpenCV model files) |
| Frontend lint / unit / build | `cd frontend && npm run lint && npm test && npm run build` | lint clean, 25 pass, build OK |
| Browser e2e (Playwright, Chromium, fake camera device) | `cd frontend && PYTHON=<venv>/bin/python PLAYWRIGHT_MODULE=<path-to>/playwright node e2e/run.mjs` | 24 passed, 0 failed |
| Ten scenarios | `cd backend && python -m tools.run_scenarios [--json out.json]` | 11 PASS, 0 FAIL |
| Firmware contract | `pytest tests/test_firmware_contract.py` | 3 passed |

All run on throw-away databases (`ENVIRONMENT=test`); they never touch your real database. The e2e script builds the frontend into `.next-e2e` and removes it afterwards.

**Face recognition in these runs is SIMULATED** (`tests/fakes.py` tagged images). The real YuNet/SFace models were not run, so accuracy and the 0.363 threshold are uncalibrated. To try real faces: `python -m tools.run_scenarios --real-faces <dir>` (NOT TESTED).

## Scenarios

Scenario output lists expected, actual, API status/code, attendance rows before/after, PASS/FAIL: successful attendance; simulator route producing the same decision; unknown card; inactive card; unenrolled; wrong face; missing face template; duplicate (same event id, then new event); 12-way concurrent scans; closed session; deactivated device.

## Demo dataset and manual testing

```bash
cd backend
python -m app.demo init                 # separate DB (DEMO_DATABASE_URL, default sqlite:///./data/demo.db)
python -m app.demo status
python -m app.demo reset --yes          # only deletes a database carrying the demo marker
```

Credentials are written (mode 0600, gitignored) to `backend/data/demo-credentials.txt`. Run the API with `DATABASE_URL` pointing at the demo DB, sign in as the demo administrator, enrol faces on **Face enrollment**, open a session, then use **Local testing** (`/dev/simulate`). The simulator uses the same `/api/v1/device/...` routes as a board, via the administrator session and `X-Simulated-Device`; it works only for simulation devices and never in production. Real webcam in a real browser: NOT TESTED (e2e uses Chromium's fake camera).

## Diagnostics

Administrator page **System diagnostics** (`GET /api/v1/system/diagnostics`) reports database, migrations, indexes, recognizer, device heartbeat and more. Statuses: ok / warn / fail / info / off / unknown; it never reports "ready" without a passing check.

## Not tested

Compiled firmware and physical boards; real recognizer accuracy; real browser webcam permission prompt; PostgreSQL; load beyond the 20-way concurrency run.

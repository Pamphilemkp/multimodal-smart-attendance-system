# Testing plan

Automated tests live in `backend/tests`. They use a temporary SQLite file, Alembic's migration applied to that file, and a scripted face adapter. They do not use real students, real photos, or a camera.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pytest
```

The latest local run on this workspace is recorded in [implementation-report.md](implementation-report.md).

## What the suite covers

| Area | Tests |
| --- | --- |
| Health and readiness | `test_health_and_ready` |
| Admin login, CSRF, logout, `/auth/me` | `test_login_csrf_and_me` |
| Login rate limit | `test_login_rate_limit` |
| Teacher cannot create students or change settings | `test_teacher_permissions` |
| Student validation and duplicate student numbers | `test_student_validation_and_duplicate` |
| UID normalization | `test_uid_normalization` |
| Assign, duplicate UID, unknown card, inactive card | `test_rfid_assignment_and_lookup` |
| Session, no face, multiple faces, too small, mismatch, match, duplicate attendance, device auth | `test_verification_flow` |
| Expiry, camera connection failure, invalid image, size limit | `test_expiry_camera_and_invalid_image` |
| Manual override plus audit, face deletion | `test_manual_override_and_face_delete` |
| Database unique constraint | `test_attendance_constraint` |
| Development simulation uses the same service and rejects a student id | `test_dev_simulation_uses_same_service` |
| Dashboard, reports, CSV | `test_dashboard_and_reports` |
| Capture waits for the configured delay | `test_capture_delay_is_awaited` |
| Real adapter without models does not match | `test_opencv_adapter_does_not_invent_a_match` |
| YuNet on a blank image when the ONNX files exist | `test_yunet_on_blank_image_when_models_exist` |
| Production factory does not reference the test adapter | `test_factory_is_not_the_test_adapter` |
| Alembic upgrade matches the model metadata | `test_alembic_upgrade_creates_schema` |
| Nicosia timezone load, DST, and config validation | `test_time.py` |
| Session resolution, enrollment, authorization, simulator, corrections | `test_academic.py` |
| Named RFID and face failures, including a closed session during a pending check | `test_failure_scenarios.py` |
| DEMO seed idempotency, password refusal, and the additive campus migration | `test_seed_demo.py` |
| Staff activity labels | `frontend` `npm test` (`lib/activity.test.mjs`). The API returns raw keys such as `auth.login`. The dashboard maps them |
| Serial line parser and reconnect | `test_parse_rfid_lines`, `test_serial_loop_reconnects_and_dispatches` |
| HTTP camera rejects a non-image body | `test_http_camera_validates_bytes` |

The mismatch case enrolls two students and checks that only the card holder's template ids are passed to `verify`.

`test_yunet_on_blank_image_when_models_exist` skips when `backend/models` has no YuNet file, which is the CI default. Locally, with the zoo files present, a uniform 240×320 image returns `no_face`.

## Frontend

```powershell
cd frontend
npm test
npm run lint
npm run build
```

`npm test` runs the activity-label and browser-message checks with `node --test`. It does not open a browser.

CI (`.github/workflows/ci.yml`) runs backend pytest on Ubuntu with Python 3.14, then frontend `npm ci`, lint, and build on Node 22.

## Manual checklist (browser)

These were not driven in a browser for the activity-layout and webcam pass. Pytest and `npm test` cover the label map, the camera-message helper, and the network-message helper. A person still needs to confirm the pixels and the laptop camera.

1. Sign in and open **Overview**. A staff row shows a title such as **Signed In**, the full name on its own line, then a date and a time separated by a middle dot, for example `December 5, 2026` and `01:00 AM`. The name is not glued to the timestamp. Narrow the window and confirm the lines wrap instead of colliding.
2. Open **Activity** and confirm the staff audit uses the same layout. The verification-failures tab shows the device and the time on separate lines.
3. With `DEV_RFID_SIMULATION` false, open `/dev/simulate` if the link is hidden, or confirm the navigation omits **Development Simulation**, and the page text tells you to set `DEV_RFID_SIMULATION=true` in `backend/.env` and restart.
4. Turn the flag on, restart the API, sign in as an administrator, and open **Development Simulation**. Select a device and a card. The response JSON is the server's. The student name comes from that response, not from a student picker.
5. Allow the camera. Confirm a countdown, one capture, and a result. Attendance text says a row was saved only after both checks succeed.
6. Block the camera permission and confirm the permission-denied message. Unplug or disable the camera and confirm the unavailable message.
7. Stop the API and submit a scan. Confirm: "The server could not be reached. Check that the API is running, then try again."

## Hardware checklist

The bench checks in [hardware-integration.md](hardware-integration.md) are not part of pytest. They need the Arduino, the RC522, and the ESP32 boards. They were not executed.

## Calibration

After hardware can capture a real face, follow [face-recognition.md](face-recognition.md). That procedure is manual and does not belong in the unit suite, because it needs consenting people and the room where the node will sit.

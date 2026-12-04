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
| Serial line parser and reconnect | `test_parse_rfid_lines`, `test_serial_loop_reconnects_and_dispatches` |
| HTTP camera rejects a non-image body | `test_http_camera_validates_bytes` |

The mismatch case enrolls two students and checks that only the card holder's template ids are passed to `verify`.

`test_yunet_on_blank_image_when_models_exist` skips when `backend/models` has no YuNet file, which is the CI default. Locally, with the zoo files present, a uniform 240×320 image returns `no_face`.

## Frontend

```powershell
cd frontend
npm run lint
npm run build
```

CI (`.github/workflows/ci.yml`) runs backend pytest on Ubuntu with Python 3.14, then frontend `npm ci`, lint, and build on Node 22.

## Hardware checklist

The bench checks in [hardware-integration.md](hardware-integration.md) are not part of pytest. They need the Arduino, the RC522, and the ESP32 boards. They were not executed.

## Calibration

After hardware can capture a real face, follow [face-recognition.md](face-recognition.md). That procedure is manual and does not belong in the unit suite, because it needs consenting people and the room where the node will sit.

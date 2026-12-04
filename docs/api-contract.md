# API contract

Base path: `/api/v1`. Interactive documentation: `/docs`.

Staff calls use cookies. Device calls use a header. Times in JSON are UTC. The attendance date and `attendance_time_local` use the school timezone.

## Authentication

| Cookie | HttpOnly | Path | Use |
| --- | --- | --- | --- |
| `access_token` | yes | `/` | JWT, default 15 minutes |
| `refresh_token` | yes | `/api/v1/auth` | Opaque token, stored as a hash, default 7 days |
| `csrf_token` | no | `/` | Sent back as `X-CSRF-Token` on POST, PUT, PATCH, and DELETE |

Device routes under `/api/v1/device` do not use the CSRF cookie. Every other mutation does. Login is rate-limited per client address (default 10 attempts in 60 seconds). Failures return a generic message. Responses do not include stack traces.

| Method | Path | Who |
| --- | --- | --- |
| POST | `/auth/login` | Public. Body `{ "email", "password" }`. Sets the three cookies |
| POST | `/auth/refresh` | Refresh cookie plus CSRF |
| POST | `/auth/logout` | Access cookie plus CSRF. Revokes the refresh token |
| GET | `/auth/me` | Access cookie |
| GET | `/auth/csrf` | Issues a CSRF cookie when the browser has none |

Roles are `administrator` and `teacher`. Teachers can read catalog data, read reports, and record manual attendance. Administrators create and change students, cards, classrooms, devices, face enrollment, settings, and staff accounts. Deleting a student, classroom, device, or card deactivates it. Past attendance stays.

## Health

| Method | Path | Response |
| --- | --- | --- |
| GET | `/health` | `{ "status": "ok" }` |
| GET | `/ready` | Database and recognition status. HTTP 503 when the database is unreachable |

`recognition_operational` is true only when YuNet and SFace have loaded. A missing model directory is a configuration state, not a successful match.

## Catalog

All of these require a staff session. List endpoints accept `page`, `page_size`, and `sort`. Students also accept `q` and `is_active`.

| Method | Path | Admin write |
| --- | --- | --- |
| GET, POST | `/students` | POST |
| GET, PATCH, DELETE | `/students/{student_id}` | PATCH, DELETE |
| GET | `/students/{student_id}/face/status` | |
| POST | `/students/{student_id}/face/enroll` | multipart `image` and `consent_acknowledged=true` |
| DELETE | `/students/{student_id}/face` | deletes templates and revokes consent |
| GET, POST | `/rfid-cards` | POST body `{ student_id, card_uid, replace }` |
| PATCH, DELETE | `/rfid-cards/{card_id}` | |
| GET, POST | `/classrooms` | POST |
| GET, PATCH, DELETE | `/classrooms/{classroom_id}` | |
| GET, POST | `/devices` | POST returns `api_key` once |
| GET, PATCH, DELETE | `/devices/{device_pk}` | GET does not return the key |
| POST | `/devices/{device_pk}/rotate-key` | returns a new key once |
| GET, POST | `/users` | administrators |
| PATCH | `/users/{user_id}` | administrators |

Card UIDs are trimmed, separators are removed, and letters are uppercased. Length is not fixed. `a3:b2-914c` and `A3B2914C` are the same card. The UID is unique across active and inactive rows; assigning a UID that already exists updates that row instead of inserting a duplicate. `replace: true` deactivates the student's other active cards.

## Device gateway

Header on every call: `X-Device-Key: <secret shown once>`.

The scan body is `{ "device_id", "event_id", "card_uid" }` and forbids extra fields.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/device/rfid/scans` | Start or replay a scan |
| GET | `/device/sessions/{session_id}` | Poll |
| POST | `/device/sessions/{session_id}/image` | Multipart field `image` |
| POST | `/device/sessions/{session_id}/capture` | Server waits, then GETs the device capture URL |

The response is always:

```json
{
  "status": "pending",
  "result_code": "VERIFICATION_PENDING",
  "display_message": "Look at camera",
  "session_id": 15,
  "expires_at": "2026-12-04T09:40:30+00:00",
  "attendance_created": false
}
```

`status` is `pending` or `completed`. Result codes and the firmware mapping are in [device-communication-protocol.md](device-communication-protocol.md).

HTTP 401 means the key is missing or unknown. HTTP 403 means `device_id` does not match the key. HTTP 404 means the session belongs to another device. HTTP 422 means the JSON is invalid.

## Staff verification

These mirror the device image and capture actions for a signed-in operator. They still use the session that the RFID scan created. They do not accept a student id in place of the card.

| Method | Path |
| --- | --- |
| GET | `/verification/{session_id}` |
| POST | `/verification/{session_id}/image` |
| POST | `/verification/{session_id}/capture` |

The staff payload adds `student_id`, `device_id`, `card_uid`, `face_similarity`, and timestamps. Similarity is present when a comparison ran. It is not an accuracy percentage.

## Attendance and reports

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/attendance` | Filters `on_date`, `student_id`, `classroom_id`, `device_id`, `method` |
| GET | `/attendance/{record_id}` | One record |
| GET | `/attendance/summary/today` | Counts for the school-local date |
| GET | `/attendance/reports/daily?on_date=` | Daily report |
| GET | `/attendance/reports/classroom?classroom_id=&on_date=` | One classroom |
| GET | `/attendance/reports/students/{student_id}` | Student history |
| GET | `/attendance/export` | CSV |
| POST | `/attendance/manual` | `{ student_id, classroom_id, reason, attendance_date? }` |

`reason` must be at least 8 characters. `verification_method` is `rfid_face` or `manual_override`.

## Dashboard, settings, development

| Method | Path |
| --- | --- |
| GET | `/dashboard/summary` |
| GET | `/activity/failures` |
| GET | `/audit-logs` |
| GET, PUT | `/settings` |
| GET | `/settings/recognition` |
| POST | `/settings/recognition/reload` |
| POST | `/dev/rfid/simulate` | same body as a device scan. HTTP 404 when simulation is disabled |

The summary counts active students, cards, face profiles, classrooms, active devices, devices seen inside the online window, today's verified attendance, today's manual attendance, and today's failed attempts. Recent activity comes from the audit log. Empty lists are empty. The dashboard does not invent numbers.

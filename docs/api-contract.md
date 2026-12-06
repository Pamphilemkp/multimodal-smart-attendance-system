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

Roles are `administrator` and `teacher`. Teachers can read catalog data, read reports, record manual attendance, and open or close a session only for a class and course they are assigned to. They cannot create, update, or delete faculties, departments, programs, courses, classes, enrollments, timetables, or another faculty's records. Administrators create, update, and delete students, departments, programs, cards, buildings, classrooms, devices, classes, courses, enrollments, lecturer assignments, timetables, academic years, semesters, face enrollment, settings, and staff accounts, and they can open or close any session. `DELETE` removes the row when nothing else uses it and returns HTTP 204. If a student, attendance, a verification session, or another kept record still uses it, `DELETE` returns HTTP 409, the row stays, and the message says to deactivate it instead. `POST /{id}/deactivate` is the separate deactivate path. It does not run when delete is clicked and the row is free to delete. Past attendance is not cascade-deleted.

A student is registered with `department_id` and optional `program_id`. `class_name` is optional and is not the teaching-group class. When a department is set and `class_name` is omitted, the stored label becomes the department name so older rows still have a readable group. Class codes such as `st 101` are stored as `st101`.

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
| GET, POST | `/academic-units` | POST is admin. Faculty, school, institute, or vocational school. `{ name, code?, unit_kind }`. `code` is optional. |
| GET, PATCH, DELETE | `/academic-units/{unit_id}` | admin write. DELETE removes the row or returns 409. POST `.../deactivate` deactivates |
| GET, POST | `/departments` | POST is admin. `{ name, code?, academic_unit_id }`. Name is required. Code is optional, and two blank codes are allowed. |
| GET, PATCH, DELETE | `/departments/{department_id}` | admin write. DELETE removes a department with no dependents, or returns 409. POST `.../deactivate` deactivates |
| GET, POST | `/programs` | POST is admin. `{ name, department_id, degree_level, code? }`. Level is associate, undergraduate, master, doctoral, or certificate. Code is optional and the form does not ask for one. |
| GET, PATCH, DELETE | `/programs/{program_id}` | admin write. DELETE removes the row or returns 409. POST `.../deactivate` deactivates |
| GET, POST | `/academic-years` | POST is admin. `{ name, starts_on, ends_on, code? }`. The name is a label such as `2026-2027`. |
| GET, PATCH, DELETE | `/academic-years/{year_id}` | admin write. DELETE removes the row or returns 409. POST `.../deactivate` deactivates |
| GET, POST | `/semesters` | POST is admin. `{ name, academic_year_id, starts_on, ends_on, term, code? }` with term `fall`, `spring`, or `summer` |
| GET, PATCH, DELETE | `/semesters/{semester_id}` | admin write. DELETE removes the row or returns 409. POST `.../deactivate` deactivates |
| GET, POST | `/buildings` | POST. `{ name, code? }`. A name is enough. A repeated non-null code is HTTP 409 |
| PATCH, DELETE | `/buildings/{building_id}` | admin. DELETE removes the building when no room uses it, otherwise 409. POST `.../deactivate` deactivates |
| GET, POST | `/classrooms` | POST `{ name, location?, building_id?, code? }`. The name is the room label. Code is optional. |
| GET, PATCH, DELETE | `/classrooms/{classroom_id}` | |
| GET, POST | `/devices` | POST returns `api_key` once |
| GET, PATCH, DELETE | `/devices/{device_pk}` | GET does not return the key |
| POST | `/devices/{device_pk}/rotate-key` | returns a new key once |
| GET, POST | `/users` | administrators. Role `teacher` is a lecturer |
| PATCH, DELETE | `/users/{user_id}` | administrators. DELETE removes a lecturer with no assignments or attendance, or returns 409. POST `.../deactivate` deactivates and refuses the last administrator |
| GET, POST | `/school-classes` | POST is admin |
| PATCH, DELETE | `/school-classes/{class_id}` | admin |
| POST | `/school-classes/{class_id}/students` | admin. Body `{ student_id }`. This is class membership, not the student's department |
| GET | `/student-class-assignments` | |
| PATCH, DELETE | `/student-class-assignments/{assignment_id}` | admin. DELETE removes the membership. POST `.../deactivate` ends it and keeps the row |
| GET, POST | `/courses` | POST is admin. `{ name, code?, description?, department_id?, program_id?, semester_id? }` |
| PATCH, DELETE | `/courses/{course_id}` | admin |
| GET | `/enrollments` | |
| POST | `/courses/{course_id}/enrollments` | admin. Body `{ student_id, school_class_id }` |
| PATCH, DELETE | `/enrollments/{enrollment_id}` | admin. PATCH can change course, class, or student. DELETE removes the enrollment and leaves attendance |
| GET, POST | `/teacher-class-assignments` | POST is admin |
| PATCH, DELETE | `/teacher-class-assignments/{assignment_id}` | admin |
| GET, POST | `/teacher-course-assignments` | POST is admin. Body `{ user_id, course_id, school_class_id }` |
| PATCH, DELETE | `/teacher-course-assignments/{assignment_id}` | admin |
| GET, POST | `/timetable` | POST is admin. Overlaps are HTTP 409 |
| PATCH, DELETE | `/timetable/{entry_id}` | admin |
| GET | `/devices/{device_pk}/events` | recent scans, no API key |
| GET | `/rfid-cards/{card_id}/history` | assignment history, no secrets |

A class code is required. Course, faculty, department, building, and room codes are optional. A blank code is stored as null. When a code is sent, it is trimmed and internal spaces are removed, in the order typed. Case is kept, so `st 101` is stored as `st101`. Names, descriptions, and locations keep their internal spaces. Device ids are not rewritten this way. A device id may contain letters, numbers, dash, and underscore, and a space is rejected. An RFID card is identified by its UID. A room is identified by its name.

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
  "state": "pending",
  "result_code": "VERIFICATION_PENDING",
  "display_message": "Look at camera",
  "session_id": 15,
  "expires_at": "2026-12-04T09:40:30+00:00",
  "attendance_created": false,
  "scanned_at": "2026-12-04T09:40:00+00:00",
  "student_name": "Ada Lovelace",
  "student_number": "S100",
  "enrolled": true,
  "school_class_code": "cu111",
  "course_name": "Computer Networks",
  "room_name": "Lab 2",
  "face_verification_required": true,
  "image_required": true,
  "face_enrolled": true
}
```

`scanned_at` is the server UTC time of the RFID request. The request body is unchanged and still rejects a client timestamp. `state` matches `status`. Student fields are omitted as null when the card is unknown. `image_required` on the poll is true only while a picture is still required.

`status` is `pending` or `completed`. Result codes and the firmware mapping are in [device-communication-protocol.md](device-communication-protocol.md). A device row has `device_mode` `physical` or `simulation`. `online` is true only for a physical device with a recent successful device call. A simulation row is not reported as online.

HTTP 401 means the key is missing or unknown. HTTP 403 means `device_id` does not match the key. HTTP 404 means the session belongs to another device. HTTP 422 means the JSON is invalid. HTTP 429 means the device scan or image rate limit was hit. Capture fetches only the saved camera URL, and it rejects file URLs, unexpected schemes, link-local addresses, and metadata hosts.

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
| GET | `/attendance` | Filters `on_date`, `student_id`, `classroom_id`, `device_id`, `method`, `course_id`, `school_class_id`, `status`, `teacher_user_id`, `attendance_session_id` |
| GET | `/attendance/{record_id}` | One record |
| PATCH | `/attendance/{record_id}/correction` | Admin. `{ status, reason }`. Does not change `rfid_scanned_at` |
| GET | `/attendance/summary/today` | Counts for the school-local date |
| GET | `/attendance/reports/daily?on_date=` | Daily report |
| GET | `/attendance/reports/classroom?classroom_id=&on_date=` | One classroom |
| GET | `/attendance/reports/students/{student_id}` | Student history |
| GET | `/attendance/export` | CSV |
| POST | `/attendance/manual` | `{ student_id, classroom_id, reason, attendance_date? }` |

`reason` must be at least 8 characters. `verification_method` is `rfid_face` or `manual_override`.

Session routes:

| Method | Path | Who |
| --- | --- | --- |
| GET | `/attendance-sessions` | Staff. Teachers see assigned classes |
| POST | `/attendance-sessions/open` | Authorized teacher or admin. Does not mark students present |
| POST | `/attendance-sessions/{id}/close` | Same authorization |
| POST | `/attendance-sessions/{id}/cancel` | Same authorization. Body `{ reason }` |
| GET | `/attendance-sessions/{id}` | Staff who can see it |
| GET | `/attendance-sessions/{id}/activity` | Scans and present rows |
| GET | `/teaching/today` | Today's and this week's timetable for the signed-in user |

Open from the timetable with `{ "timetable_entry_id" }`. The server copies course, class, teacher, classroom, and times from that entry. A manual open sends `course_id`, `school_class_id`, `classroom_id`, and `manual_reason` (at least 8 characters) and is audited. A second open session in the same classroom or class is HTTP 409.

`rfid_scanned_at` is the server UTC time of the RFID request. `verified_at` is when the face check succeeded. `recorded_at` is when the row was saved. `attendance_time_local` and `rfid_scanned_at_local` are the official scan time in `SCHOOL_TIMEZONE` (default `Asia/Nicosia`). New session attendance is unique per student and session. Older rows stay unique per student, classroom, and school-local date.

## Dashboard, settings, development

| Method | Path |
| --- | --- |
| GET | `/dashboard/summary` |
| GET | `/activity/failures` |
| GET | `/audit-logs` |
| GET, PUT | `/settings` |
| GET | `/settings/recognition` |
| POST | `/settings/recognition/reload` |
| POST | `/dev/rfid/simulate` | Administrator plus CSRF. Same body as a device scan. HTTP 404 when `DEV_RFID_SIMULATION` is false or `ENVIRONMENT` is production. Does not use a device API key |

The summary counts active students, cards, face profiles, classrooms, active devices, devices seen inside the online window, today's verified attendance, today's manual attendance, and today's failed attempts. Recent activity comes from the audit log. Empty lists are empty. The dashboard does not invent numbers.


## Additions (integrity and simulator pass)

- `POST /api/v1/academic/enrollments/{id}/transfer` body `{"school_class_id": int}` moves an active enrollment to another section of the same course (409 on conflict).
- `POST /api/v1/device/heartbeat` (device key) -> `{"recorded": true}`; moves `last_heartbeat_at` only for real keys.
- `GET /api/v1/system/diagnostics` (administrator) -> list of checks with status ok/warn/fail/info/off/unknown.
- Device routes accept an administrator cookie + CSRF + header `X-Simulated-Device: <device_id>` instead of `X-Device-Key`, only for active simulation-mode devices, never in production. Such scans are recorded with source `development_simulation`.
- Device payloads include `last_heartbeat_at`; `link_state` may be `inactive`.

## Locations (administrator writes, any signed-in user reads)

- `GET /api/v1/locations/tree` nested University → Campus → Building → Floor → Room → Devices.
- `GET|POST /api/v1/universities`, `PATCH /universities/{id}`, `POST /universities/{id}/deactivate|activate`.
- `GET|POST /api/v1/campuses` (`university_id` required), same verbs.
- `GET|POST /api/v1/floors` (`building_id`, `level`, `name`), same verbs; one floor per level per building.
- Buildings take an optional `campus_id`; rooms (`/classrooms`) take an optional `floor_id` (must belong to the room's building). `POST /buildings/{id}/activate` and `POST /classrooms/{id}/activate` were added.
- 409 when deactivating a parent with active children or a room with an active device; 404 when a parent is missing or inactive. Device payloads include `location_path`.

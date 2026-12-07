# Architecture

The system is one monorepo with two processes. The browser never stores a long-lived token in `localStorage`. The classroom node never sends a student id.

```text
Browser (Next.js, same origin)
    |  HttpOnly cookies, CSRF header on mutations
    v
Next.js rewrite /api/*  -->  FastAPI /api/v1
                                |  services
                                v
                         SQLite (or PostgreSQL later)
                                ^
Classroom node -----------------+
    X-Device-Key
    RFID scan, poll, image or capture
```

## Backend layers

| Layer | Responsibility |
| --- | --- |
| `api/v1/routes` | HTTP, status codes, who is calling |
| `schemas` | Validation. Device scan bodies reject extra fields, so a student id from hardware is a 422 |
| `services` | RFID lookup, sessions, attendance transactions, audit |
| `models` | SQLAlchemy tables. Queries are explicit; there is no hidden relationship graph |
| `recognition` | YuNet detection and SFace cosine comparison |
| `devices` | JPEG/PNG decode, ESP32-CAM HTTP fetch, optional USB camera, optional serial RFID |

Staff routes require the access cookie. Mutations also require the double-submit CSRF cookie and `X-CSRF-Token`. Device routes use `X-Device-Key` and do not use the staff CSRF cookie. Device handlers compare the header with a SHA-256 hash and update `last_seen_at` only after that succeeds. A device row with no recent `last_seen_at` is not treated as online.

## Attendance rule

The card selects the student. The face check loads templates for that student and that model only. The comparison function never receives another student's embedding.

A match and the attendance insert run in one transaction. The official time is the server UTC instant when the RFID request was accepted (`rfid_scanned_at`). Face verification later stores `verified_at` and `recorded_at` without replacing that instant. Display uses `SCHOOL_TIMEZONE` (`Asia/Nicosia` unless configured otherwise) through IANA `zoneinfo`.

An RFID scan is accepted only when the device's classroom has one open attendance session and the student is enrolled in that session's class and course. Opening a session does not insert attendance. New rows are unique per student and session (`attendance_session_id`, and `period_key` of the form `session:<id>`). Rows created before sessions remain unique per student, classroom, and school-local date. A conflict returns `ALREADY_MARKED`.

`device_events` is unique on `(device_node_id, event_id)`. A repeated event returns the stored response and does not open a second session.

The session lifetime defaults to 30 seconds and is configurable from 5 to 300. Expiry is checked before recognition, so a frame that arrives late cannot become attendance.

## Time

The machine clock is UTC. Reports and the attendance date use the IANA zone in `SCHOOL_TIMEZONE`, default `Asia/Nicosia`. On 4 December 2026 that zone is EET (UTC+2). In summer the same zone is EEST (UTC+3). The code uses `zoneinfo` rather than a fixed offset.

## Face data

Enrollment stores an encrypted embedding, the model name, and the model version. The photo is decoded and measured; a downscaled, encrypted preview is stored for the student page (`services/profile_photo.py`). Embeddings are Fernet-encrypted with `FACE_EMBEDDING_KEY`. Student and face-status responses do not include the embedding. Logs are not given passwords, API keys, images, or embeddings.

Consent is a row with purpose `attendance_verification`. Deleting the enrollment deletes the template rows and revokes the consent.

## Recognition adapter boundary

`app.recognition.factory` constructs `OpenCvSFaceAdapter` only. Tests replace the process-wide adapter with `ScriptedRecognitionAdapter` from `tests/fakes.py`. Production code does not import that class. The scripted adapter matches a probe image only when the decrypted template bytes for the passed-in student equal the probe token. A test asserts that a second student's template id is never passed in.

## Configuration and database portability

`app.core.config.Settings` reads the environment. Secrets shorter than 16 characters, placeholder values, a Fernet key that does not parse, and a JWT secret equal to `SECRET_KEY` are rejected. `ENVIRONMENT=production` forces the development RFID simulation off.

SQLite enables foreign keys and a busy timeout. Alembic renders batch migrations for SQLite. The same metadata is what a PostgreSQL URL would migrate.

## What the firmware owns

LCD, the red LED, the green LED, and the buzzer stay in firmware. Python returns `result_code` and a short `display_message`. Suggested lamp and beep mapping is in the protocol document. It is not implemented on a board here.

## Offline nodes

If the school network drops, the current service has nowhere to queue a scan. A future device-side queue would keep `event_id` stable and replay `POST /api/v1/device/rfid/scans` when the link returns. The server already treats a replay of the same `event_id` as idempotent. That queue is not built.

## Academic hierarchy

The records follow the public organization of Cyprus International University. This software is not an official CIU product, and demo rooms are not real CIU rooms. A faculty, school, or department is stored by name, with an optional short code. A program stores a name and degree level. A course stores a name and an optional course code. A class code such as `cu111` or `st202` stays required. An academic year is a label such as `2026-2027`, and a semester is Fall, Spring, or Summer. Sources: [Faculties and Schools](https://ciu.edu.tr/en/about-us/faculties-and-schools), the [Computer Engineering department](https://eng.ciu.edu.tr/department/computer-engineering/), its [course list](https://bologna.ciu.edu.tr/en/programs/computer-engineering-undergraduate-17wetu0/courses), and the [academic calendar](https://ciu.edu.tr/en/study/academic-calendar).

```text
University
  Faculty or School          academic_units.unit_kind
    Department               departments
      Program                programs.degree_level
        Course               a subject in a semester
          Class              school_classes, codes such as cu111 or st202
Academic year
  Semester                   fall, spring, or summer
Campus
  Building                   example names only
    Classroom                a physical room
```

A student's identity is a department, and a program when one is chosen. Enrollment in a class is separate: the class is the teaching group that meets in a classroom. Administrators create, update, delete, and deactivate these records. Delete removes a row that nothing else uses. If attendance, a verification session, or another kept record still points at it, delete returns HTTP 409 and leaves that history in place. Deactivate is separate and does not delete attendance. Lecturers can open their own sessions and read the timetable. They cannot delete a department or another faculty's records. That check is on the API, not only in the dashboard.

## Frontend

The dashboard is a client-rendered JavaScript app. `lib/api.js` sends cookies and the CSRF header. A 401 refreshes once through `/api/v1/auth/refresh` and then retries. Pages cover overview, students, RFID cards, devices, academics, attendance, reports, activity, settings, and Local testing. Local testing stays in the menu when the simulator flag is off. The scan route returns 404 in production even if the flag is set. Student registration asks for a department. Class on the Academics page means a teaching group such as `cu111` or `st202`.

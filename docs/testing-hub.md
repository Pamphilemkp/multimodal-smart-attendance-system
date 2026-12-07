# Test with your computer camera

This page is for trying attendance before the electronics are finished. You use one screen, **Local testing**, at [http://127.0.0.1:3000/dev/simulate](http://127.0.0.1:3000/dev/simulate). The menu name is **Local testing**.

A card identifies the student. The laptop camera checks that student's enrolled face. Attendance is saved only when both succeed. Opening a session does not mark the class present.

A **course** is the subject. A **class** is the teaching group, with a code such as `cu111` or `st202`. That is what you open a session for. A **room** is only the place name stored on the class, such as a lab. It is not a second record you create before you can take attendance. The device follows that class.

## 1. How to use the hub

Sign in as an administrator. A lecturer who is assigned to the class can open the session from **My classes** or from this page, but only an administrator can run the simulated card scan.

Create these records if they are not there yet. Names are enough for a faculty, a department, a program, and a course. A class still needs a code. The room is a place name on that class.

1. **Academics**. Add a faculty or school, a department, and, if you want one, a program. Add a **Class** with a code such as `cu111`, a name, and a **Room** such as `Lab 2`. Add a **Course** by name. A course code is optional. On the class you can also choose the device that sits in that room, after the device exists.
2. **Students**. Add a student and choose that department. Open the student's page. Under **Face enrollment**, choose a JPEG or PNG of that person, tick the consent box, and press **Save face**. A small encrypted preview is kept for the student page. The page says **No enrolled face** until this is done. A later check cannot match without it.
3. **RFID cards**. Assign a card UID to that student. You will present this card. You do not pick the student as the person being marked.
4. **Academics**, **Assignments**. Add the student to the class, then enroll the student in the course for that class. If a lecturer will open the session, assign that lecturer to the class and the course under **Assignments**.
5. **Devices**. Create a device and choose that class. Leave the camera URL empty. The laptop simulator does not need the key (it signs in as the administrator). Copy the key only if a real board will need it later. It is shown once. If the class has no room yet, the page tells you to type the room name on the class.
6. **Academics**, **Timetable**, if you want a weekly lesson. Choose the course, the class, and the lecturer. The room is the one on the class. You can edit that row later. A manual test does not need a timetable row.
7. **Local testing**.
   - Under **Open a manual session**, choose the class and the course, and the date. Leave the date empty to use today in the school timezone. Write a reason of at least 8 characters. An administrator can also choose the lecturer. Press **Open manual session**. The room and the device come from the class.
   - The page then shows that the session is open, the class code, the course, the room, the date, and the device assigned to that room. The present count stays at the number of people already saved. A new session starts at zero.
   - A second open session for that class, or in its room, is refused.
8. Under **Present a card**, select a registered device. The page shows the class, the room, whether that row is a **simulation device** or a **physical device**, and the last successful device call. A row is not online because it exists. **Online** means a physical device made a successful call inside the online window. A simulation device is the laptop stand-in. It is not a physically connected terminal, and a scan from this page does not mark it online. **DEVICE_OFFLINE** on a physical row means that board has no recent call. It is not the result of pressing the scan button.
9. Choose the registered card, or type its UID. There is no student picker. Press **Scan card**. The page calls the same `POST /api/v1/device/rfid/scans` route and attendance service as a physical board, signed in as the administrator with the header `X-Simulated-Device`. That is accepted only for a device marked **simulation**, only for an administrator, and never when `ENVIRONMENT=production`. The browser does not receive a device API key.
10. The page shows the student the server resolved, whether they are enrolled in the open class and course, and the open session. Hub labels follow the real response and the camera: `READY`, `RFID_SCANNING`, `STUDENT_IDENTIFIED`, `VERIFICATION_PENDING`, `CAMERA_READY`, `CAPTURING_IMAGE`, `VERIFYING_FACE`, `FACE_VERIFIED`, `ATTENDANCE_RECORDED`, `REJECTED`, `SESSION_EXPIRED`. `NETWORK_ERROR` means the browser could not reach the API. The page does not invent a success. `ATTENDANCE_RECORDED` is shown only when the server result is `FACE_VERIFIED` and `attendance_created` is true.
11. On `VERIFICATION_PENDING` the laptop camera opens. Allow the browser prompt. The preview asks you to position one face. Nothing needs to be pressed: about 3 seconds after the scan the camera opens, counts down from 3 and sends one JPEG (**Try again** repeats it if the camera failed). A banner above the result says why the attempt was accepted or rejected. The request carries the verification session id only.
12. Read the result in the words on the page and the `attendance_created` flag. **It matches** together with a saved row means attendance was saved. **It does not match** means it was not saved.
13. Recent events list the server timestamps in `Asia/Nicosia` (or `SCHOOL_TIMEZONE` when that was changed) for display only. The official time remains the server UTC clock.

Closing the camera, finishing the check, or leaving the page stops the camera.

If you opened the session on **My classes** instead, press **Continue this session on Local testing**. That is the same open session.

Enroll the face on the student page before you expect a match. The card list and the testing page both say **enrolled face** or **no enrolled face**.

## 2. Start the programs on Windows

Use two PowerShell windows. Do not copy an example env file over one that already exists. Add the simulator flag yourself. Do not commit `.env`.

From the repository root, backend window:

```powershell
cd backend
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Open `backend\.env` and add this line if it is missing, or change it to true. Then save the file.

```text
DEV_RFID_SIMULATION=true
```

Leave `ENVIRONMENT=development`. Restart the API after you change the file. If this is the first time on this machine, the install, database upgrade, administrator account, and model download are in the root README under **Backend (PowerShell)**. If the API says the database is missing a column, from `backend` with the virtual environment active run `python -m alembic upgrade head`. Do not delete the database. The start command is:

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend window:

```powershell
cd frontend
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm install
npm run dev
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000) and sign in. Then open **Local testing**.

If the flag is missing or false, **Local testing** says: Set DEV_RFID_SIMULATION=true in backend/.env and restart the API. Production ignores the flag. The simulator route stays HTTP 404 in production.

Stop each program with Ctrl+C.

The camera works on `http://localhost` or `http://127.0.0.1`, and on HTTPS. Another plain `http` address is blocked by the browser.

## 3. What the result means

| What you see | Meaning |
| --- | --- |
| It matches. Attendance was saved | The face matched the enrolled face of the student on the card, and one attendance row was stored. |
| It does not match. Attendance was not saved | A face was found and it was not that student's enrolled face. |
| No face was found | The picture had no usable face, or the face was too small or too unclear. |
| More than one face was in the picture | Nobody was verified. |
| This student has no enrolled face | There is no template to compare. Enroll a face on the student page. |
| The verification window expired | The picture arrived too late. Scan the card again. |
| The attendance session is closed | The session was ended, including while a check was still waiting. Nothing new was saved. |
| This student is not enrolled in the open class and course | The card is known, but that student is not in this class and course. |
| This card is unknown | The UID is not an active card for an active student. |
| This student is already marked | This session already has attendance for that student. A second row was not saved. |
| No attendance session is open in this device's room | Open a manual session for the class that device belongs to. |
| The device is not in the session's room | The selected device belongs to a different room from the open session. |
| More than one session is open in this room | The server will not guess the course. End the extra session. |
| Camera permission was denied | Allow the camera for this site, then try again. Nothing was uploaded. |
| No camera was found | This computer has no camera the browser can open. |
| The camera is unavailable | It is disconnected or another program is using it. |
| The server could not be reached | The browser could not reach the API. The hub label is `NETWORK_ERROR`. |
| DEVICE_OFFLINE | A physical device has no recent successful call. The laptop scan does not use this label as its own result. |
| Simulation device | The selected row is the laptop hub, not a connected terminal. |

Only a saved row is attendance. A green browser message is not enough by itself: the page also says whether a record was saved. The server field `attendance_created` is true only when the row exists.

## 4. The same flow with the electronics later

Python does not drive pins. The boards send a card and a picture. The server returns a result. The firmware shows the LCD, the LEDs, and the buzzer from that result.

Two ways to send the card are already described. They use the same attendance check as **Local testing**.

- An Arduino Uno with an RC522 can send one line over USB serial: `RFID:` followed by the card UID, then a newline. Example: `RFID:A3B2914C`. The line is 115200 baud. This path has been tested with a fake serial port only.
- An ESP32 posts JSON to `POST /api/v1/device/rfid/scans` with the header `X-Device-Key`. The body is `device_id`, `event_id`, and `card_uid`. It does not send a student id. The key is the one shown once when the device was created.

The response includes `result_code`, `display_message`, and `attendance_created`. The firmware shows `display_message` on the character LCD. It lights the green LED only for `FACE_VERIFIED`. Other completed codes light the red LED and use the failure beep, except `ALREADY_MARKED`, which is a short neutral beep and leaves both LEDs off. `VERIFICATION_PENDING` means show `Look at camera` and take a picture. The mapping is in [device-communication-protocol.md](device-communication-protocol.md).

The picture uses the same verification idea as the laptop. The board uploads one JPEG or PNG to `POST /api/v1/device/sessions/{session_id}/image` with the same `X-Device-Key` and the multipart field `image`. The server compares that image only with the enrolled face of the student on the card. It does not keep the JPEG. Do not assume the ESP32-CAM serves `/capture`. A per-device camera URL exists, and it is unconfirmed until someone has fetched a real JPEG from the URL the firmware actually serves. Leave that URL empty until then.

Only `attendance_created: true` means attendance was stored. A lit LED, a successful HTTP connection, or a local timeout is not attendance.

A manual session opened on the computer is an open session in that room. The device in that room sees it. The timetable can still be edited. The scan uses the open session, not a guess from the weekly grid.

## 5. What is still untested on real hardware

None of the following has been run on the boards for this repository.

- RC522 reads on the Arduino Uno, including whether the Uno's 5 V signal pins are safe for the 3.3 V MFRC522.
- The serial line `RFID:<uid>` from a real Arduino.
- ESP32-CAM upload. A CameraWebServer build on core 2.0.11 hit a boot-mode error. Do not assume `/capture`.
- The proposed ESP32-CAM to ESP32-WROOM UART wiring. The WROOM's role and pins are unconfirmed.
- LCD text, the red LED, the green LED, and the buzzer on a real node.
- A face threshold measured from this school's own photos. The configured starting point is `0.363`. It has not been lowered for this test, and it is not a measured error rate.

The laptop path is the stand-in until those checks are done on a bench. The sketches, the `SCAN` line, and the lamp table are in [hardware/README.md](../hardware/README.md). Wiring notes that are still unconfirmed are also in [hardware-integration.md](hardware-integration.md).

Camera permission denied, no camera, and a disconnected camera are states of this page. They upload nothing. They were not exercised in a browser for this document unless a later report says a browser was driven.

## Registration in one place

Add student (Students page) can also take the RFID card UID, the class and the course, and does all steps in one save. The student's own page has the same card and class-and-course panels, plus face enrollment (**Save face**, which needs consent). The RFID cards page only lists, edits and deactivates cards. On Academics, new students are added with the "Class and course" form; the separate course-enrollment form now appears only when you edit or transfer an existing enrollment.

## Local testing screen (card wallet and reader)

- **Lessons** start by themselves from the timetable (`AUTO_TIMETABLE_SESSIONS`, default on; the check runs when the page lists sessions, when a teaching board loads, and on every scan, so no background job is needed) and end by themselves when the slot ends. **Stop lesson** (teacher or administrator) closes it; a lesson that was stopped is not restarted by the timetable. **Reopen lesson** works until the slot's end time, after which only a new manual session can be opened. Manual sessions are unchanged.
- The **Card wallet** holds one grey Cyprus International University style ID card per registered student (portrait, name, number, department, UID, face on file) and three unregistered cards (`FA11E001`-`FA11E003`, no photo). **Drag a card onto the reader pad**, or click a card and press **Tap selected card**; touch screens use the click route. The reader mirrors the terminal: a 16x2 display shows the server's `display_message` (16 characters or fewer, the same text the Arduino prints) and three LEDs show waiting, accepted and rejected. The browser display is a simulation: it does not prove the LCD wiring, fonts or LED pins of the physical hardware.
- The side navigation is a drawer opened and closed with the hamburger button in the top bar (closed by default, so the page uses the full width, on phones too).
- One search box filters the wallet by name, student ID or card UID; a UID that matches no card offers **Scan UID ...**. The photo of the scanned student appears directly under the reader.
- Recent events were removed from this screen; see **Activity** and **Devices**.

- The face camera opens as a **popup over the page** (Escape or Close camera dismisses it) only after the server accepted the card for an active, enrolled student (`VERIFICATION_PENDING`). It shows a large 3-2-1 countdown, then "Checking your face…", then closes on the result.

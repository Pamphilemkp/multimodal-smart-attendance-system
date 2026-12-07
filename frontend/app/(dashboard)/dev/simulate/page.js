"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import WebcamCapture from "../../../../components/WebcamCapture";
import { useSession } from "../../../../components/Session";
import { Banner, Button, CodeName, Field, SelectInput, TextInput } from "../../../../components/ui";
import { api } from "../../../../lib/api";
import { describeRequestError } from "../../../../lib/clientErrors.mjs";
import { codeNameLabel } from "../../../../lib/codes.mjs";
import { deviceLinkLabel, isSimulationDevice } from "../../../../lib/devices.mjs";
import { HUB_PHASE_TEXT, deviceLinkPhase, formatCampusTime, isNetworkFailure, phaseForScanResult } from "../../../../lib/hubPhase.mjs";
import { badgeClass, explainResult, resultNotice } from "../../../../lib/results";

const DISABLED = "Set DEV_RFID_SIMULATION=true in backend/.env and restart the API.";

function courseLabel(course) {
  if (!course) return "";
  return course.code ? codeNameLabel(course.code, course.name) : course.name;
}

function classLabel(item) {
  if (!item) return "";
  const base = codeNameLabel(item.code, item.name);
  return item.room_name ? `${base} · Room ${item.room_name}` : base;
}

export default function SimulatePage() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [enabled, setEnabled] = useState(null);
  const [production, setProduction] = useState(false);
  const [catalog, setCatalog] = useState({ courses: [], classes: [], devices: [], cards: [], teachers: [] });
  const [openSessions, setOpenSessions] = useState([]);
  const [manual, setManual] = useState({
    course_id: "",
    school_class_id: "",
    teacher_user_id: "",
    session_date: "",
    reason: "Laptop attendance test",
  });
  const [active, setActive] = useState(null);
  const [form, setForm] = useState({ device_id: "", card_uid: "", card_choice: "", event_id: "" });
  const [result, setResult] = useState(null);
  const [student, setStudent] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraIn, setCameraIn] = useState(null);
  const [busy, setBusy] = useState(false);
  const [phase, setPhase] = useState("READY");
  const [events, setEvents] = useState([]);
  const [zone, setZone] = useState("Asia/Nicosia");

  const loadCatalog = useCallback(async () => {
    const [courses, classes, devicePage, cardPage, sessions] = await Promise.all([
      api("/api/v1/courses?page_size=100&is_active=true"),
      api("/api/v1/school-classes?page_size=100&is_active=true"),
      api("/api/v1/devices?page_size=100&is_active=true"),
      api("/api/v1/rfid-cards?page_size=100&is_active=true"),
      api("/api/v1/attendance-sessions?status=open"),
    ]);
    let teachers = [];
    if (admin) {
      try {
        const people = await api("/api/v1/users?page_size=100");
        teachers = people.items.filter((item) => item.role === "teacher" && item.is_active);
      } catch {
        teachers = [];
      }
    }
    const next = {
      courses: courses.items,
      classes: classes.items,
      devices: devicePage.items,
      cards: cardPage.items,
      teachers,
    };
    setCatalog(next);
    setOpenSessions(sessions);
    return { devices: devicePage.items, sessions };
  }, [admin]);

  useEffect(() => {
    let cancelled = false;
    api("/api/v1/settings")
      .then(async (settings) => {
        const on = Boolean(settings.dev_rfid_simulation) && settings.environment !== "production";
        if (cancelled) return;
        setZone(settings.school_timezone || "Asia/Nicosia");
        setProduction(settings.environment === "production");
        setEnabled(on);
        if (!on) return;
        const loaded = await loadCatalog();
        if (cancelled) return;
        const params = new URLSearchParams(window.location.search);
        const wanted = params.get("session");
        const match = wanted ? loaded.sessions.find((item) => String(item.id) === wanted) : null;
        if (match) {
          setActive(match);
          const device = deviceForSession(match, loaded.devices);
          if (device) setForm((current) => ({ ...current, device_id: device.device_id }));
        } else if (loaded.devices[0]) {
          setForm((current) => ({ ...current, device_id: current.device_id || loaded.devices[0].device_id }));
        }
      })
      .catch((err) => {
        if (!cancelled) setError(describeRequestError(err));
      });
    return () => {
      cancelled = true;
      setCameraOpen(false);
    };
  }, [loadCatalog]);

  useEffect(() => {
    const device = catalog.devices.find((item) => item.device_id === form.device_id);
    if (!enabled || !device) return undefined;
    let cancelled = false;
    api(`/api/v1/devices/${device.id}/events`)
      .then((rows) => {
        if (!cancelled) setEvents(Array.isArray(rows) ? rows : []);
      })
      .catch((err) => {
        if (!cancelled && isNetworkFailure(err)) setPhase("NETWORK_ERROR");
      });
    return () => {
      cancelled = true;
    };
  }, [enabled, form.device_id, catalog.devices, result]);

  function chooseSession(session) {
    setActive(session);
    setCameraOpen(false);
    const device = deviceForSession(session, catalog.devices);
    if (device) setForm((current) => ({ ...current, device_id: device.device_id }));
  }

  async function startManual(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    const chosen = catalog.classes.find((item) => String(item.id) === String(manual.school_class_id));
    if (!chosen?.room_name) {
      setError("Add a room name on this class before opening a session.");
      return;
    }
    const already = openSessions.find((item) => String(item.school_class_id) === String(manual.school_class_id) && item.status === "open");
    if (already) {
      setNotice("This class already has an open session. That session is selected, so a second one is not created.");
      chooseFresh(already, catalog.devices);
      return;
    }
    const body = {
      course_id: Number(manual.course_id),
      school_class_id: Number(manual.school_class_id),
      manual_reason: manual.reason,
    };
    if (manual.session_date) body.session_date = manual.session_date;
    if (manual.teacher_user_id) body.teacher_user_id = Number(manual.teacher_user_id);
    try {
      const session = await api("/api/v1/attendance-sessions/open", { method: "POST", body });
      setNotice("Manual session opened. Students are not marked present.");
      setManual({ course_id: "", school_class_id: "", teacher_user_id: "", session_date: "", reason: "" });
      const loaded = await loadCatalog();
      const fresh = loaded.sessions.find((item) => item.id === session.id) || session;
      chooseFresh(fresh, loaded.devices);
    } catch (err) {
      setError(describeRequestError(err));
    }
  }

  function chooseFresh(session, devices) {
    setActive(session);
    const device = deviceForSession(session, devices);
    if (device) setForm((current) => ({ ...current, device_id: device.device_id }));
  }

  async function endSession() {
    if (!active) return;
    setError("");
    try {
      const session = await api(`/api/v1/attendance-sessions/${active.id}/close`, { method: "POST" });
      setActive(session);
      setCameraOpen(false);
      setNotice("Attendance session closed. A face check that was still waiting is not saved.");
      await loadCatalog();
    } catch (err) {
      setError(describeRequestError(err));
    }
  }

  useEffect(() => {
    if (cameraIn === null) return undefined;
    const timer = setTimeout(() => {
      if (cameraIn <= 1) {
        setCameraIn(null);
        setCameraOpen(true);
      } else {
        setCameraIn(cameraIn - 1);
      }
    }, 1000);
    return () => clearTimeout(timer);
  }, [cameraIn]);

  const attemptNotice = resultNotice(result);

  async function scan(event) {
    event.preventDefault();
    setError("");
    setStudent(null);
    setCameraOpen(false);
    setCameraIn(null);
    setBusy(true);
    setPhase("RFID_SCANNING");
    const cardUid = form.card_choice || form.card_uid;
    const deviceId = form.device_id;
    try {
      // The same route and the same checks a physical terminal uses. Only the credential differs:
      // the signed-in administrator acts for a device that is marked "simulation".
      const response = await api("/api/v1/device/rfid/scans", {
        method: "POST",
        headers: { "X-Simulated-Device": deviceId },
        body: {
          device_id: deviceId,
          card_uid: cardUid,
          event_id: form.event_id || `sim-${Date.now()}`,
        },
      });
      setResult(response);
      setForm((current) => ({ ...current, event_id: "" }));
      setPhase(phaseForScanResult(response));
      if (response.student_name) {
        setStudent({
          student_name: response.student_name,
          student_number: response.student_number,
          school_class_code: response.school_class_code,
          course_name: response.course_name,
          classroom_name: response.room_name,
          room_name: response.room_name,
          program_name: response.program_name,
          program_note: response.program_note,
          face_enrolled: response.face_enrolled,
          enrolled: response.enrolled,
          rfid_scanned_at_local: formatCampusTime(response.scanned_at, zone),
        });
      }
      if (response.session_id) {
        const detail = await api(`/api/v1/device/sessions/${response.session_id}`, { headers: { "X-Simulated-Device": deviceId } });
        setStudent((current) => ({
          ...current,
          ...detail,
          enrolled: detail.enrolled ?? response.enrolled,
        }));
      }
      if (response.result_code === "VERIFICATION_PENDING" && response.session_id) {
        setPhase("VERIFICATION_PENDING");
        setCameraIn(3);
      }
      const device = catalog.devices.find((item) => item.device_id === form.device_id);
      if (device) {
        api(`/api/v1/devices/${device.id}/events`).then(setEvents).catch(() => setEvents([]));
      }
    } catch (err) {
      setPhase(isNetworkFailure(err) ? "NETWORK_ERROR" : "REJECTED");
      setError(describeRequestError(err));
    } finally {
      setBusy(false);
    }
  }

  async function verifyBlob(blob) {
    if (!result?.session_id) return;
    setPhase("VERIFYING_FACE");
    const body = new FormData();
    body.append("image", blob, "webcam.jpg");
    try {
      const simulated = { "X-Simulated-Device": form.device_id };
      const response = await api(`/api/v1/device/sessions/${result.session_id}/image`, { method: "POST", body, headers: simulated });
      setResult(response);
      setCameraOpen(false);
      setPhase(phaseForScanResult(response));
      const detail = await api(`/api/v1/device/sessions/${result.session_id}`, { headers: simulated });
      setStudent((current) => ({ ...current, ...detail }));
    } catch (err) {
      setPhase(isNetworkFailure(err) ? "NETWORK_ERROR" : "REJECTED");
      setError(describeRequestError(err));
      throw err;
    }
  }

  if (enabled === null && !error) return <p className="text-sm text-slate-500">Checking local testing…</p>;
  if (enabled === null && error) {
    return (
      <div className="space-y-3">
        <h1 className="text-2xl font-semibold">Local testing</h1>
        <Banner>{error}</Banner>
      </div>
    );
  }
  if (!enabled) {
    return (
      <div className="space-y-3">
        <p className="text-xs font-semibold uppercase tracking-[0.14em] text-amber-800">Local testing</p>
        <h1 className="text-2xl font-semibold">Local testing</h1>
        <Banner kind="info">{DISABLED}</Banner>
        {production ? <p className="text-sm text-slate-600">Production ignores this flag.</p> : null}
      </div>
    );
  }

  const cardUid = form.card_choice || form.card_uid;
  const chosenClass = catalog.classes.find((item) => String(item.id) === String(manual.school_class_id)) || null;
  const selectedCard = catalog.cards.find((card) => card.card_uid === cardUid);
  const selectedDevice = catalog.devices.find((device) => device.device_id === form.device_id);
  const roomDevices = active?.room_devices || [];
  const deviceRoomMismatch = Boolean(active && selectedDevice && selectedDevice.classroom_id !== active.classroom_id);

  return (
    <div className="space-y-4">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.14em] text-amber-800">Local testing</p>
        <h1 className="text-2xl font-semibold">Local testing</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-600">
          Use an open session, pick a card, and scan. The page sends the card UID to the same device route a physical terminal uses. The server finds the student from the card, checks the student, the card, the enrollment, the room, and the open session, and only then asks for a camera picture. This page never enrolls a student or writes attendance itself, so a student who is not enrolled is rejected exactly as at the door.
        </p>
      </div>
      <p className="text-sm text-slate-600">
        <Link className="text-teal-800" href="/academics">Academics</Link>
        {" · "}
        <Link className="text-teal-800" href="/devices">Devices</Link>
        {" · "}
        <Link className="text-teal-800" href="/students">Students</Link>
        {" · "}
        <Link className="text-teal-800" href="/rfid">RFID cards</Link>
        {" · "}
        <Link className="text-teal-800" href="/teaching">My classes</Link>
      </p>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>

      <form onSubmit={startManual} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2">
        <div className="md:col-span-2">
          <h2 className="font-semibold">1. Open a manual session</h2>
          <p className="mt-1 text-sm text-slate-500">
            Pick the class and the course. If that class is already open, the existing session is used.
          </p>
        </div>
        <Field label="Class code">
          <SelectInput value={manual.school_class_id} onChange={(event) => setManual({ ...manual, school_class_id: event.target.value })} required>
            <option value="">Select</option>
            {catalog.classes.map((item) => (
              <option key={item.id} value={item.id}>{classLabel(item)}</option>
            ))}
          </SelectInput>
        </Field>
        <Field label="Course">
          <SelectInput value={manual.course_id} onChange={(event) => setManual({ ...manual, course_id: event.target.value })} required>
            <option value="">Select</option>
            {catalog.courses.map((item) => (
              <option key={item.id} value={item.id}>{courseLabel(item)}</option>
            ))}
          </SelectInput>
        </Field>
        <p className="md:col-span-2 text-sm text-slate-600">
          {chosenClass
            ? (chosenClass.room_name
              ? `Room ${chosenClass.room_name}. The device in that room is used for the scan.`
              : "This class has no room yet. Type a room name on the class in Academics.")
            : "The room is the place name on the class."}
        </p>
        <Field label="Date">
          <TextInput type="date" value={manual.session_date} onChange={(event) => setManual({ ...manual, session_date: event.target.value })} />
        </Field>
        {admin && (
          <Field label="Lecturer">
            <SelectInput value={manual.teacher_user_id} onChange={(event) => setManual({ ...manual, teacher_user_id: event.target.value })}>
              <option value="">No lecturer on this session</option>
              {catalog.teachers.map((item) => (
                <option key={item.id} value={item.id}>{item.full_name}</option>
              ))}
            </SelectInput>
          </Field>
        )}
        <Field label="Reason">
          <TextInput value={manual.reason} onChange={(event) => setManual({ ...manual, reason: event.target.value })} required minLength={8} placeholder="Testing before the electronics are connected" />
        </Field>
        <div className="md:col-span-2">
          <Button type="submit">Open manual session</Button>
          <p className="mt-2 text-xs text-slate-500">Leave the date empty to use today in the school timezone. The end of the session is 45 minutes after it opens unless you started it from the timetable.</p>
        </div>
      </form>

      {openSessions.length > 0 && (
        <section className="rounded-2xl border border-teal-200 bg-teal-50 p-4 text-sm">
          <h2 className="font-semibold">Sessions already open</h2>
          <ul className="mt-2 space-y-2">
            {openSessions.map((session) => (
              <li key={session.id} className="flex flex-wrap items-center justify-between gap-2">
                <span dir="ltr">
                  <CodeName code={session.school_class_code} name={session.school_class_name} />
                  {" · "}
                  {session.course_name}
                  {" · Room "}
                  {session.classroom_name}
                  {" · "}
                  {deviceText(session)}
                </span>
                <Button type="button" tone="quiet" onClick={() => chooseSession(session)}>Use this session</Button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {active && (
        <section className="space-y-2 rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-semibold">Open session</h2>
              <p className="mt-1">
                Status <span className="font-medium">{active.status}</span>
                {" · "}
                {active.activation_mode === "manual" ? "Opened manually" : "Opened from the timetable"}
                {" · "}
                Present {active.present_count}. Opening the session did not mark the class present.
              </p>
            </div>
            {active.status === "open" && (
              <Button type="button" tone="danger" onClick={endSession}>End session</Button>
            )}
          </div>
          <p dir="ltr">Class code <CodeName code={active.school_class_code} name={active.school_class_name} /> · Room {active.classroom_name}</p>
          <p dir="ltr">Course {courseLabel({ code: active.course_code, name: active.course_name })}</p>
          {active.program_name ? <p dir="ltr">Program {active.program_name}</p> : <p>Program is optional. A scan can continue without one.</p>}
          <p dir="ltr">Date {active.session_date}{active.teacher_name ? ` · Lecturer ${active.teacher_name}` : ""}</p>
          <p dir="ltr">Device in this room: {deviceText(active)}</p>
          {roomDevices.length === 0 && (
            <Banner kind="info">No device is assigned to this room. Assign one on Devices, then come back. A scan from a device in another room cannot see this session.</Banner>
          )}
        </section>
      )}

      <form onSubmit={scan} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2">
        <div className="md:col-span-2">
          <h2 className="font-semibold">2. Present a card</h2>
          <p className="mt-1 text-sm text-slate-500">
            Choose the card. The scan is checked exactly as a physical terminal scan is. A student who is not enrolled in this class and course is rejected, and a second scan of someone already present does not create another attendance row.
          </p>
        </div>
        {!admin && <p className="md:col-span-2 text-sm text-slate-600">Only an administrator can run the simulated scan. A lecturer can still open the session above. The device in that room will use it.</p>}
        <Field label="Simulation device in the room">
          <SelectInput value={form.device_id} onChange={(event) => { setForm({ ...form, device_id: event.target.value }); setPhase("READY"); setEvents([]); }} required>
            <option value="">Select</option>
            {(active ? catalog.devices.filter((device) => device.classroom_id === active.classroom_id) : catalog.devices).filter(isSimulationDevice).map((device) => (
              <option key={device.id} value={device.device_id}>
                {device.device_id} · {device.name} · {device.classroom_name || "no room"} · {deviceLinkLabel(device)}
              </option>
            ))}
          </SelectInput>
        </Field>
        {selectedDevice && (
          <div className="md:col-span-2 rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm">
            <p className="font-medium">{deviceLinkLabel(selectedDevice)}</p>
            <p dir="ltr">Class {classForDevice(selectedDevice, catalog.classes)}</p>
            <p dir="ltr">Room {selectedDevice.room_name || selectedDevice.classroom_name || "No room on this device"}</p>
            <p>
              Last successful device call:{" "}
              {selectedDevice.last_seen_at
                ? `${formatCampusTime(selectedDevice.last_seen_at, zone)} (${zone}, display only)`
                : "No successful device call"}
            </p>
            {isSimulationDevice(selectedDevice) ? (
              <p>This record is for the laptop hub. It is not a physically connected terminal. A scan from this page does not mark it online.</p>
            ) : (
              <p>
                {deviceLinkPhase(selectedDevice) === "DEVICE_OFFLINE"
                  ? "DEVICE_OFFLINE: this physical device has no recent successful call. That label is the device link, not the result of pressing simulate."
                  : "Online means a device call succeeded inside the online window. A database row by itself is not online."}
              </p>
            )}
            <p className="text-slate-500">Hub state: {phase}. {HUB_PHASE_TEXT[phase]}</p>
          </div>
        )}
        <Field label="Registered card">
          <SelectInput
            value={form.card_choice}
            onChange={(event) => setForm({ ...form, card_choice: event.target.value, card_uid: event.target.value })}
          >
            <option value="">Type a UID instead</option>
            {catalog.cards.map((card) => (
              <option key={card.id} value={card.card_uid}>
                {card.card_uid} · {card.student_name} · {card.face_enrolled ? "enrolled face" : "no enrolled face"}
              </option>
            ))}
          </SelectInput>
        </Field>
        <Field label="Or enter a UID">
          <TextInput value={form.card_uid} onChange={(event) => setForm({ ...form, card_uid: event.target.value, card_choice: "" })} required={!form.card_choice} />
        </Field>
        <Field label="Event id (optional)">
          <TextInput value={form.event_id} onChange={(event) => setForm({ ...form, event_id: event.target.value })} />
        </Field>
        {selectedCard && (
          <p className="md:col-span-2 text-sm text-slate-600">
            This card is registered to {selectedCard.student_name}. The page is not choosing that person as the attendance subject.
            {" "}
            {selectedCard.face_enrolled ? "An enrolled face is on file." : "No enrolled face yet."}
            {" "}
            <Link className="text-teal-800" href={`/students/${selectedCard.student_id}`}>Open the student page to enroll a face.</Link>
          </p>
        )}
        {deviceRoomMismatch && (
          <Banner kind="info">This device is not in the open session&apos;s room. The scan will not use that session. Choose the device listed above.</Banner>
        )}
        <div>
          <Button type="submit" disabled={busy || !admin}>{busy ? "Scanning…" : "Scan card"}</Button>
        </div>
      </form>

      {student && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <h2 className="font-semibold">Student from the card</h2>
          <p className="mt-1 text-slate-500">Returned by the server after the scan.</p>
          <p className="mt-2 font-medium text-slate-900" dir="ltr">
            {student.student_name} · {student.student_number}
          </p>
          <p className="text-slate-600" dir="ltr">
            <CodeName code={student.school_class_code} name={student.school_class_name || "Class"} />
            {" · "}
            {student.course_name || "Course"}
            {" · "}
            {student.room_name || student.classroom_name || "Room"}
            {" · "}
            {student.program_name || "No program"}
          </p>
          {student.program_note && !/no single program/i.test(student.program_note) ? <p className="text-slate-600">{student.program_note}</p> : null}
          <p className="text-slate-600">{student.face_enrolled ? "Enrolled face is on file for this student." : "No enrolled face. A picture of this person cannot match."}</p>
          <p className="text-slate-600">
            {student.enrolled === true
              ? "Enrolled in the open class and course."
              : student.enrolled === false
                ? "Not enrolled in the open class and course."
                : "Enrollment is reported when an open session was checked."}
          </p>
          <p className="text-slate-500">Scan time {student.rfid_scanned_at_local || formatCampusTime(result?.scanned_at, zone) || "recorded by the server"} ({zone}, display only). The stored time is the server UTC clock.</p>
        </section>
      )}

      {attemptNotice && (
        <div role="status" aria-live="polite">
          <Banner kind={attemptNotice.kind}>
            <strong>{attemptNotice.title}.</strong> {attemptNotice.text}
            {cameraIn !== null && <> Camera starts in {cameraIn}…</>}
          </Banner>
        </div>
      )}

      {cameraOpen && result?.result_code === "VERIFICATION_PENDING" && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4">
          <h2 className="mb-2 font-semibold">3. Laptop camera</h2>
          {student?.face_enrolled === false && (
            <Banner kind="info">This student has no enrolled face. The picture will be checked and will not match. Enroll a face on the student page first if you want a saved attendance row.</Banner>
          )}
          <WebcamCapture autoStart onCapture={verifyBlob} onClose={() => setCameraOpen(false)} onPhase={setPhase} />
        </section>
      )}

      {result && (
        <section className="space-y-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <h2 className="font-semibold">Result</h2>
          <p className="text-sm text-slate-600">Hub state {phase}. {HUB_PHASE_TEXT[phase]}</p>
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full px-2 py-0.5 text-xs ${badgeClass(result.result_code)}`}>{result.result_code}</span>
            <span className="text-slate-500">attendance_created {result.attendance_created ? "true" : "false"}</span>
          </div>
          <p className="text-base text-slate-900">{explainResult(result.result_code, result.display_message)}</p>
          <p dir="ltr">
            {result.school_class_code || "Class"}
            {" · "}
            {result.course_name || "Course"}
            {" · "}
            {result.room_name || "Room"}
            {" · "}
            {result.program_name || "No program"}
          </p>
          {result.program_note && !/no single program/i.test(result.program_note) ? <p className="text-slate-600">{result.program_note}</p> : null}
          <Banner kind={result.attendance_created && result.result_code === "FACE_VERIFIED" ? "success" : "info"}>
            {result.attendance_created && result.result_code === "FACE_VERIFIED"
              ? "Attendance was saved for the student on this card."
              : "No attendance record was saved."}
          </Banner>
          <p className="text-slate-500">
            Verification session {result.session_id || "none"} · scanned_at {result.scanned_at || "not returned"} (server UTC)
            {result.face_verification_required ? " · face verification required" : ""}
            {result.image_required ? " · image still required" : ""}
          </p>
        </section>
      )}

      <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
        <h2 className="font-semibold">Recent events</h2>
        <p className="mt-1 text-slate-500">Times below are {zone} for display only. The official time stays the server UTC value on the event.</p>
        {events.length === 0 && <p className="mt-2 text-slate-500">No scans for the selected device yet.</p>}
        <ul className="mt-2 space-y-1">
          {events.map((item) => (
            <li key={item.id} dir="ltr">
              {item.created_at_local || formatCampusTime(item.created_at, zone)} · {item.event_type} · {item.result_code || item.processing_status}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function classForDevice(device, classes) {
  const matches = classes.filter((item) => item.classroom_id && item.classroom_id === device.classroom_id);
  if (device.school_class_code) return `${device.school_class_code}${device.school_class_name ? ` · ${device.school_class_name}` : ""}`;
  if (matches.length === 1) return `${matches[0].code} · ${matches[0].name}`;
  if (matches.length > 1) return matches.map((item) => item.code).join(", ");
  return "No class on this room yet";
}

// The simulator can only drive a device marked "simulation". A physical terminal needs its own key.
function deviceForSession(session, devices) {
  const sims = devices.filter((item) => item.classroom_id === session.classroom_id && isSimulationDevice(item));
  return sims[0] || null;
}

function deviceText(session) {
  const devices = session.room_devices || [];
  if (devices.length === 0) return "no device in this room";
  return devices.map((device) => `${device.device_id} · ${device.name}`).join(", ");
}

"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import WebcamCapture from "../../../../components/WebcamCapture";
import { useSession } from "../../../../components/Session";
import { Avatar, Banner, Button, CodeName, Field, Pager, SelectInput, TextInput } from "../../../../components/ui";
import { api } from "../../../../lib/api";
import { describeRequestError } from "../../../../lib/clientErrors.mjs";
import { codeNameLabel } from "../../../../lib/codes.mjs";
import { deviceLinkLabel, isSimulationDevice } from "../../../../lib/devices.mjs";
import { HUB_PHASE_TEXT, deviceLinkPhase, formatCampusTime, isNetworkFailure, phaseForScanResult } from "../../../../lib/hubPhase.mjs";
import { pageSlice } from "../../../../lib/paging.mjs";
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
  const [eventPageNumber, setEventPageNumber] = useState(1);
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
  const photoStudentId = result?.student_id || student?.student_id || selectedCard?.student_id || null;
  const steps = [
    { label: "Session", done: Boolean(active) },
    { label: "Card", done: Boolean(result) },
    { label: "Camera", done: ["VERIFYING_FACE", "FACE_VERIFIED", "ATTENDANCE_RECORDED"].includes(phase) || (result && result.result_code !== "VERIFICATION_PENDING" && Boolean(result.session_id)) },
    { label: "Result", done: Boolean(result) && result.result_code !== "VERIFICATION_PENDING" },
  ];
  const currentStep = steps.findIndex((item) => !item.done);
  const eventPage = pageSlice(events, eventPageNumber, 8);
  const noticeTone = {
    success: "border-emerald-300 bg-gradient-to-br from-emerald-50 to-white text-emerald-950",
    error: "border-rose-300 bg-gradient-to-br from-rose-50 to-white text-rose-950",
    info: "border-sky-200 bg-gradient-to-br from-sky-50 to-white text-sky-950",
  };
  const noticeIcon = { success: "✓", error: "✕", info: "i" };
  const noticeIconTone = { success: "bg-emerald-600", error: "bg-rose-600", info: "bg-sky-600" };

  return (
    <div className="space-y-5">
      <header className="overflow-hidden rounded-3xl bg-gradient-to-br from-teal-900 via-teal-800 to-emerald-700 p-6 text-white shadow-lg">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-teal-100">Local testing</p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">Local testing</h1>
        <p className="mt-2 max-w-3xl text-sm text-teal-50/90">
          Scan a card, look at the camera, see the verdict. This page uses the same device route as a physical terminal: the server finds the student from the card and checks enrollment, room, session and face. It never enrolls anyone or writes attendance itself.
        </p>
        <nav className="mt-4 flex flex-wrap gap-2 text-xs">
          {[["/academics", "Academics"], ["/devices", "Devices"], ["/students", "Students"], ["/rfid", "RFID cards"], ["/teaching", "My classes"]].map(([href, label]) => (
            <Link key={href} href={href} className="rounded-full bg-white/15 px-3 py-1 font-medium text-white hover:bg-white/25">{label}</Link>
          ))}
        </nav>
        <ol className="mt-5 grid grid-cols-4 gap-2" aria-label="Progress">
          {steps.map((item, index) => (
            <li key={item.label} className={`rounded-xl px-3 py-2 text-xs font-medium ${item.done ? "bg-white text-teal-900" : index === currentStep ? "bg-white/25 text-white ring-2 ring-white/70" : "bg-white/10 text-teal-100"}`}>
              <span className="mr-1.5 inline-flex h-5 w-5 items-center justify-center rounded-full bg-teal-900/20 text-[11px]">{item.done ? "✓" : index + 1}</span>
              {item.label}
            </li>
          ))}
        </ol>
      </header>

      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>

      <div className="grid gap-5 lg:grid-cols-5">
        <div className="space-y-5 lg:col-span-2">
          <form onSubmit={startManual} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-5 shadow-sm">
            <div>
              <h2 className="text-base font-semibold">1. Open a manual session</h2>
              <p className="mt-1 text-sm text-slate-500">Pick the class and the course. If that class is already open, the existing session is used.</p>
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
            <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
              {chosenClass
                ? (chosenClass.room_name
                  ? `Room ${chosenClass.room_name}. The device in that room is used for the scan.`
                  : "This class has no room yet. Type a room name on the class in Academics.")
                : "The room is the place name on the class."}
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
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
            </div>
            <Field label="Reason">
              <TextInput value={manual.reason} onChange={(event) => setManual({ ...manual, reason: event.target.value })} required minLength={8} placeholder="Testing before the electronics are connected" />
            </Field>
            <div>
              <Button type="submit">Open manual session</Button>
              <p className="mt-2 text-xs text-slate-500">Leave the date empty to use today in the school timezone. The session ends 45 minutes after it opens unless it came from the timetable.</p>
            </div>
          </form>

          {openSessions.length > 0 && (
            <section className="rounded-2xl border border-teal-200 bg-teal-50 p-4 text-sm">
              <h2 className="font-semibold">Sessions already open</h2>
              <ul className="mt-2 space-y-2">
                {openSessions.map((session) => (
                  <li key={session.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-white/70 px-3 py-2">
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
            <section className="space-y-2 rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-white p-5 text-sm shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-base font-semibold">Open session</h2>
                  <p className="mt-1">
                    <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-900">{active.status}</span>
                    {" "}
                    {active.activation_mode === "manual" ? "Opened manually" : "Opened from the timetable"}
                    {" · "}
                    Present {active.present_count}. Opening the session did not mark the class present.
                  </p>
                </div>
                {active.status === "open" && (
                  <Button type="button" tone="danger" onClick={endSession}>End session</Button>
                )}
              </div>
              <dl className="grid gap-x-4 gap-y-1 text-slate-700 sm:grid-cols-2" dir="ltr">
                <div><dt className="text-xs text-slate-500">Class code</dt><dd><CodeName code={active.school_class_code} name={active.school_class_name} /></dd></div>
                <div><dt className="text-xs text-slate-500">Room</dt><dd>{active.classroom_name}</dd></div>
                <div><dt className="text-xs text-slate-500">Course</dt><dd>{courseLabel({ code: active.course_code, name: active.course_name })}</dd></div>
                <div><dt className="text-xs text-slate-500">Program</dt><dd>{active.program_name || "Optional. A scan can continue without one."}</dd></div>
                <div><dt className="text-xs text-slate-500">Date</dt><dd>{active.session_date}{active.teacher_name ? ` · Lecturer ${active.teacher_name}` : ""}</dd></div>
                <div><dt className="text-xs text-slate-500">Device in this room</dt><dd>{deviceText(active)}</dd></div>
              </dl>
              {roomDevices.length === 0 && (
                <Banner kind="info">No device is assigned to this room. Assign one on Devices, then come back. A scan from a device in another room cannot see this session.</Banner>
              )}
            </section>
          )}

          <form onSubmit={scan} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-5 shadow-sm">
            <div>
              <h2 className="text-base font-semibold">2. Present a card</h2>
              <p className="mt-1 text-sm text-slate-500">
                A student who is not enrolled in this class and course is rejected, and a second scan of someone already present does not create another attendance row.
              </p>
            </div>
            {!admin && <p className="text-sm text-slate-600">Only an administrator can run the simulated scan. A lecturer can still open the session above. The device in that room will use it.</p>}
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
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                <p className="text-sm font-medium text-slate-800">{deviceLinkLabel(selectedDevice)}</p>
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
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Or enter a UID">
                <TextInput value={form.card_uid} onChange={(event) => setForm({ ...form, card_uid: event.target.value, card_choice: "" })} required={!form.card_choice} />
              </Field>
              <Field label="Event id (optional)">
                <TextInput value={form.event_id} onChange={(event) => setForm({ ...form, event_id: event.target.value })} />
              </Field>
            </div>
            {selectedCard && (
              <div className="flex items-center gap-3 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
                <Avatar studentId={selectedCard.student_id} name={selectedCard.student_name} size={44} />
                <p>
                  This card is registered to <span className="font-medium text-slate-900">{selectedCard.student_name}</span>. The page is not choosing that person as the attendance subject.
                  {" "}
                  {selectedCard.face_enrolled ? "An enrolled face is on file." : "No enrolled face yet."}
                  {" "}
                  <Link className="text-teal-800 underline" href={`/students/${selectedCard.student_id}`}>Open the student page to enroll a face.</Link>
                </p>
              </div>
            )}
            {deviceRoomMismatch && (
              <Banner kind="info">This device is not in the open session&apos;s room. The scan will not use that session. Choose the device listed above.</Banner>
            )}
            <div>
              <Button type="submit" disabled={busy || !admin}>{busy ? "Scanning…" : "Scan card"}</Button>
            </div>
          </form>
        </div>

        <div className="space-y-5 lg:col-span-3 lg:sticky lg:top-4 lg:self-start">
          {!result && !student && (
            <section className="rounded-2xl border border-dashed border-slate-300 bg-white/60 p-10 text-center text-sm text-slate-500">
              <p className="text-4xl" aria-hidden="true">▢</p>
              <p className="mt-2 text-base font-medium text-slate-700">Waiting for a card</p>
              <p className="mt-1">Open a session, choose a card and press Scan card. The student, the camera and the verdict appear here.</p>
            </section>
          )}

          {attemptNotice && (
            <div role="status" aria-live="polite" className={`flex items-start gap-4 rounded-2xl border p-5 shadow-sm ${noticeTone[attemptNotice.kind]}`}>
              <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-lg font-bold text-white ${noticeIconTone[attemptNotice.kind]}`} aria-hidden="true">{noticeIcon[attemptNotice.kind]}</span>
              <div>
                <p className="text-lg font-semibold">{attemptNotice.title}</p>
                <p className="mt-0.5 text-sm">{attemptNotice.text}{cameraIn !== null && <> Camera starts in {cameraIn}…</>}</p>
              </div>
            </div>
          )}

          {student && (
            <section className="rounded-2xl border border-[#e6dfd2] bg-white p-5 text-sm shadow-sm">
              <div className="flex items-center gap-4">
                <Avatar studentId={photoStudentId} name={student.student_name} size={72} />
                <div className="min-w-0">
                  <h2 className="truncate text-lg font-semibold text-slate-900" dir="ltr">{student.student_name}</h2>
                  <p className="text-slate-500" dir="ltr">{student.student_number} · returned by the server after the scan</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5 text-xs">
                    <span className={`rounded-full px-2 py-0.5 font-medium ${student.face_enrolled ? "bg-emerald-100 text-emerald-900" : "bg-amber-100 text-amber-950"}`}>{student.face_enrolled ? "Face on file" : "No enrolled face"}</span>
                    <span className={`rounded-full px-2 py-0.5 font-medium ${student.enrolled === true ? "bg-emerald-100 text-emerald-900" : student.enrolled === false ? "bg-rose-100 text-rose-900" : "bg-slate-100 text-slate-700"}`}>
                      {student.enrolled === true ? "Enrolled in the open class and course" : student.enrolled === false ? "Not enrolled in the open class and course" : "Enrollment reported when a session is open"}
                    </span>
                  </div>
                </div>
              </div>
              <p className="mt-3 text-slate-600" dir="ltr">
                <CodeName code={student.school_class_code} name={student.school_class_name || "Class"} />
                {" · "}
                {student.course_name || "Course"}
                {" · "}
                {student.room_name || student.classroom_name || "Room"}
                {" · "}
                {student.program_name || "No program"}
              </p>
              {student.program_note && !/no single program/i.test(student.program_note) ? <p className="text-slate-600">{student.program_note}</p> : null}
              <p className="mt-1 text-xs text-slate-500">{student.face_enrolled ? "Enrolled face is on file for this student." : "A picture of this person cannot match."} Scan time {student.rfid_scanned_at_local || formatCampusTime(result?.scanned_at, zone) || "recorded by the server"} ({zone}, display only). The stored time is the server UTC clock.</p>
            </section>
          )}

          {cameraOpen && result?.result_code === "VERIFICATION_PENDING" && (
            <section className="rounded-2xl border border-[#e6dfd2] bg-white p-5 shadow-sm">
              <h2 className="mb-2 text-base font-semibold">3. Laptop camera</h2>
              {student?.face_enrolled === false && (
                <Banner kind="info">This student has no enrolled face. The picture will be checked and will not match. Enroll a face on the student page first if you want a saved attendance row.</Banner>
              )}
              <WebcamCapture autoStart onCapture={verifyBlob} onClose={() => setCameraOpen(false)} onPhase={setPhase} />
            </section>
          )}

          {result && (
            <section className="space-y-3 rounded-2xl border border-[#e6dfd2] bg-white p-5 text-sm shadow-sm">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold">Result</h2>
                <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${badgeClass(result.result_code)}`}>{result.result_code}</span>
                <span className="text-xs text-slate-500">attendance_created {result.attendance_created ? "true" : "false"}</span>
              </div>
              <p className="text-base text-slate-900">{explainResult(result.result_code, result.display_message)}</p>
              <Banner kind={result.attendance_created && result.result_code === "FACE_VERIFIED" ? "success" : "info"}>
                {result.attendance_created && result.result_code === "FACE_VERIFIED"
                  ? "Attendance was saved for the student on this card."
                  : "No attendance record was saved."}
              </Banner>
              <p className="text-xs text-slate-500">Hub state {phase}. {HUB_PHASE_TEXT[phase]}</p>
              <details className="text-xs text-slate-600">
                <summary className="cursor-pointer font-medium text-slate-700">Technical details</summary>
                <p className="mt-2" dir="ltr">
                  {result.school_class_code || "Class"} · {result.course_name || "Course"} · {result.room_name || "Room"} · {result.program_name || "No program"}
                </p>
                {result.program_note && !/no single program/i.test(result.program_note) ? <p>{result.program_note}</p> : null}
                <p className="mt-1">
                  Verification session {result.session_id || "none"} · scanned_at {result.scanned_at || "not returned"} (server UTC)
                  {result.face_verification_required ? " · face verification required" : ""}
                  {result.image_required ? " · image still required" : ""}
                </p>
              </details>
            </section>
          )}

          <section className="rounded-2xl border border-[#e6dfd2] bg-white p-5 text-sm shadow-sm">
            <h2 className="text-base font-semibold">Recent events</h2>
            <p className="mt-1 text-xs text-slate-500">Times below are {zone} for display only. The official time stays the server UTC value on the event.</p>
            {events.length === 0 && <p className="mt-3 text-slate-500">No scans for the selected device yet.</p>}
            <ul className="mt-3 divide-y divide-slate-100">
              {eventPage.items.map((item) => (
                <li key={item.id} dir="ltr" className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span className="text-slate-600">{item.created_at_local || formatCampusTime(item.created_at, zone)}</span>
                  <span className="flex items-center gap-2">
                    <span className="text-xs text-slate-500">{item.event_type}</span>
                    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${badgeClass(item.result_code || "")}`}>{item.result_code || item.processing_status}</span>
                  </span>
                </li>
              ))}
            </ul>
            <Pager page={eventPage.page} pages={eventPage.pages} total={eventPage.total} onPage={setEventPageNumber} label="events" />
          </section>
        </div>
      </div>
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

"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import RfidCardArt from "../../../../components/RfidCardArt";
import RfidReader from "../../../../components/RfidReader";
import WebcamCapture from "../../../../components/WebcamCapture";
import { useSession } from "../../../../components/Session";
import { Avatar, Banner, Button, CodeName, Field, Modal, SelectInput, TextInput } from "../../../../components/ui";
import { api } from "../../../../lib/api";
import { UNKNOWN_CARDS } from "../../../../lib/branding.mjs";
import { describeRequestError } from "../../../../lib/clientErrors.mjs";
import { codeNameLabel } from "../../../../lib/codes.mjs";
import { isSimulationDevice } from "../../../../lib/devices.mjs";
import { HUB_PHASE_TEXT, formatCampusTime, isNetworkFailure, phaseForScanResult } from "../../../../lib/hubPhase.mjs";
import { badgeClass, explainResult, resultNotice } from "../../../../lib/results";

const DISABLED = "Set DEV_RFID_SIMULATION=true in backend/.env and restart the API.";
function newEventId() {
  return `sim-${Date.now()}-${Math.floor(Math.random() * 1e6)}`;
}

const WAITING = ["RFID_SCANNING", "VERIFICATION_PENDING", "CAMERA_READY", "CAPTURING_IMAGE", "VERIFYING_FACE"];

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
  const [catalog, setCatalog] = useState({ courses: [], classes: [], devices: [], cards: [], teachers: [], departments: {} });
  const [openSessions, setOpenSessions] = useState([]);
  const [stopped, setStopped] = useState([]);
  const [sessionsOpen, setSessionsOpen] = useState(false);
  const [manual, setManual] = useState({ course_id: "", school_class_id: "", teacher_user_id: "", session_date: "", reason: "Laptop attendance test" });
  const [active, setActive] = useState(null);
  const [deviceId, setDeviceId] = useState("");
  const [selectedUid, setSelectedUid] = useState("");
  const [draggingUid, setDraggingUid] = useState("");
  const [search, setSearch] = useState("");
  const [result, setResult] = useState(null);
  const [student, setStudent] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraIn, setCameraIn] = useState(null);
  const [busy, setBusy] = useState(false);
  const [phase, setPhase] = useState("READY");
  const [zone, setZone] = useState("Asia/Nicosia");

  const adopt = useCallback((sessions, devices) => {
    setActive((current) => {
      let next = current;
      if (current) {
        const fresh = sessions.find((item) => item.id === current.id);
        if (fresh) next = fresh;
        else if (current.status === "open") next = { ...current, status: "closed" };
      } else if (sessions[0]) {
        next = sessions[0];
      }
      if (next && next !== current && next.status === "open") {
        const device = deviceForSession(next, devices);
        if (device) setDeviceId(device.device_id);
      }
      return next;
    });
  }, []);

  const loadCatalog = useCallback(async () => {
    const [courses, classes, devicePage, cardPage, sessions, closed] = await Promise.all([
      api("/api/v1/courses?page_size=100&is_active=true"),
      api("/api/v1/school-classes?page_size=100&is_active=true"),
      api("/api/v1/devices?page_size=100&is_active=true"),
      api("/api/v1/rfid-cards?page_size=100&is_active=true"),
      api("/api/v1/attendance-sessions?status=open"),
      api("/api/v1/attendance-sessions?status=closed"),
    ]);
    let teachers = [];
    let departments = {};
    try {
      const people = await api("/api/v1/students?page_size=200");
      departments = Object.fromEntries(people.items.map((item) => [item.id, item.department_name || item.class_name || ""]));
    } catch {
      departments = {};
    }
    if (admin) {
      try {
        const people = await api("/api/v1/users?page_size=100");
        teachers = people.items.filter((item) => item.role === "teacher" && item.is_active);
      } catch {
        teachers = [];
      }
    }
    setCatalog({ courses: courses.items, classes: classes.items, devices: devicePage.items, cards: cardPage.items, teachers, departments });
    setOpenSessions(sessions);
    const now = Date.now();
    setStopped(closed.filter((item) => item.ends_at && new Date(item.ends_at).getTime() > now).slice(0, 8));
    adopt(sessions, devicePage.items);
    return { devices: devicePage.items, sessions };
  }, [admin, adopt]);

  useEffect(() => {
    let cancelled = false;
    let timer = null;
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
        const firstSim = loaded.devices.find(isSimulationDevice);
        if (firstSim) setDeviceId((current) => current || firstSim.device_id);
        // Lessons start and end by themselves from the timetable, so look again every 15 seconds.
        timer = setInterval(() => { loadCatalog().catch(() => {}); }, 15000);
      })
      .catch((err) => {
        if (!cancelled) setError(describeRequestError(err));
      });
    return () => {
      cancelled = true;
      if (timer) clearInterval(timer);
    };
  }, [loadCatalog]);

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
      setActive(already);
      setSessionsOpen(false);
      return;
    }
    const body = { course_id: Number(manual.course_id), school_class_id: Number(manual.school_class_id), manual_reason: manual.reason };
    if (manual.session_date) body.session_date = manual.session_date;
    if (manual.teacher_user_id) body.teacher_user_id = Number(manual.teacher_user_id);
    try {
      const session = await api("/api/v1/attendance-sessions/open", { method: "POST", body });
      setNotice("Manual session opened. Students are not marked present.");
      setManual({ course_id: "", school_class_id: "", teacher_user_id: "", session_date: "", reason: "" });
      setActive(session);
      const device = deviceForSession(session, catalog.devices);
      if (device) setDeviceId(device.device_id);
      await loadCatalog();
      setSessionsOpen(false);
    } catch (err) {
      setError(describeRequestError(err));
    }
  }

  async function endSession() {
    if (!active) return;
    setError("");
    try {
      const session = await api(`/api/v1/attendance-sessions/${active.id}/close`, { method: "POST" });
      setActive(session);
      setCameraOpen(false);
      setCameraIn(null);
      setNotice("Attendance session stopped. A face check that was still waiting is not saved. You can reopen it until the lesson ends.");
      await loadCatalog();
    } catch (err) {
      setError(describeRequestError(err));
    }
  }

  async function reopenSession(id) {
    setError("");
    try {
      const session = await api(`/api/v1/attendance-sessions/${id}/reopen`, { method: "POST" });
      setActive(session);
      const device = deviceForSession(session, catalog.devices);
      if (device) setDeviceId(device.device_id);
      setNotice("Session reopened. It stays open until someone stops it or the lesson ends.");
      await loadCatalog();
      setSessionsOpen(false);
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

  useEffect(() => {
    if (!cameraOpen) return undefined;
    const onKey = (event) => { if (event.key === "Escape") setCameraOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [cameraOpen]);

  const attemptNotice = resultNotice(result);

  async function scan(uid) {
    const cardUid = String(uid || "").trim();
    if (!cardUid || !deviceId) {
      setError(deviceId ? "Choose a card first." : "Choose a simulation device first.");
      return;
    }
    setError("");
    setStudent(null);
    setCameraOpen(false);
    setCameraIn(null);
    setBusy(true);
    setSelectedUid(cardUid);
    setPhase("RFID_SCANNING");
    try {
      // The same route and checks a physical terminal uses. Only the credential differs.
      const response = await api("/api/v1/device/rfid/scans", {
        method: "POST",
        headers: { "X-Simulated-Device": deviceId },
        body: { device_id: deviceId, card_uid: cardUid, event_id: newEventId() },
      });
      setResult(response);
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
        setStudent((current) => ({ ...current, ...detail, enrolled: detail.enrolled ?? response.enrolled }));
      }
      if (response.result_code === "VERIFICATION_PENDING" && response.session_id) {
        setPhase("VERIFICATION_PENDING");
        setCameraIn(3);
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
      const simulated = { "X-Simulated-Device": deviceId };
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

  const chosenClass = catalog.classes.find((item) => String(item.id) === String(manual.school_class_id)) || null;
  const simDevices = (active ? catalog.devices.filter((device) => device.classroom_id === active.classroom_id) : catalog.devices).filter(isSimulationDevice);
  const selectedDevice = catalog.devices.find((device) => device.device_id === deviceId);
  const deviceRoomMismatch = Boolean(active && selectedDevice && selectedDevice.classroom_id !== active.classroom_id);
  const needle = search.trim().toLowerCase();
  const looksLikeUid = /^[0-9a-f]{4,}$/i.test(needle);
  const cards = catalog.cards.filter((card) => !needle || `${card.student_name} ${card.student_number || ""} ${card.card_uid}`.toLowerCase().includes(needle));
  const photoStudentId = result?.student_id || student?.student_id || null;
  const waiting = busy || cameraIn !== null || result?.result_code === "VERIFICATION_PENDING" || (!result && WAITING.includes(phase)) || ["CAPTURING_IMAGE", "VERIFYING_FACE", "CAMERA_READY"].includes(phase);
  const led = waiting
    ? "wait"
    : result
      ? (result.attendance_created && result.result_code === "FACE_VERIFIED" ? "ok" : result.result_code === "ALREADY_MARKED" ? "wait" : "bad")
      : "idle";
  const noticeTone = {
    success: "border-emerald-300 bg-gradient-to-br from-emerald-50 to-white text-emerald-950",
    error: "border-rose-300 bg-gradient-to-br from-rose-50 to-white text-rose-950",
    info: "border-sky-200 bg-gradient-to-br from-sky-50 to-white text-sky-950",
  };
  const noticeIcon = { success: "✓", error: "✕", info: "i" };
  const noticeIconTone = { success: "bg-emerald-600", error: "bg-rose-600", info: "bg-sky-600" };
  const sessionLive = active?.status === "open";

  return (
    <div className="flex min-h-[640px] flex-col gap-3 lg:h-[calc(100dvh-5rem)]">
      <header className="flex flex-wrap items-center gap-3 rounded-2xl bg-gradient-to-r from-teal-900 via-teal-800 to-emerald-700 px-4 py-2 text-white shadow-lg">
        <div className="min-w-0">
          <h1 className="text-lg font-semibold leading-tight tracking-tight">Local testing</h1>
        </div>
        <div className="mx-auto flex min-w-0 flex-1 flex-wrap items-center justify-center gap-2 text-sm">
          {active ? (
            <>
              <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${sessionLive ? "bg-emerald-300 text-emerald-950" : "bg-white/20 text-white"}`}>
                <span className={`h-2 w-2 rounded-full ${sessionLive ? "animate-pulse bg-emerald-700" : "bg-white/60"}`} />
                {sessionLive ? "Lesson open" : "Lesson stopped"}
              </span>
              <span className="truncate" dir="ltr">
                <CodeName code={active.school_class_code} name={active.school_class_name} />
                {" · "}
                {active.course_name}
                {" · Room "}
                {active.classroom_name}
              </span>
              <span className="text-xs text-teal-100">{active.activation_mode === "manual" ? "Opened manually" : "From the timetable"} · Present {active.present_count}</span>
            </>
          ) : (
            <span className="text-teal-50">No lesson is running now. Lessons start by themselves from the timetable.</span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {sessionLive && <Button type="button" tone="danger" onClick={endSession}>Stop lesson</Button>}
          {active && !sessionLive && active.status === "closed" && <Button type="button" tone="quiet" onClick={() => reopenSession(active.id)}>Reopen lesson</Button>}
          <Button type="button" tone="quiet" onClick={() => setSessionsOpen(true)}>Lessons…</Button>
        </div>
      </header>

      {(error || notice) && (
        <div className="space-y-1">
          <Banner kind="success">{notice}</Banner>
          <Banner>{error}</Banner>
        </div>
      )}

      <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <section className="flex min-h-[320px] min-w-0 flex-col rounded-2xl border border-[#e6dfd2] bg-white p-3 shadow-sm lg:min-h-0">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">Card wallet</h2>
            <TextInput className="!w-full sm:!w-72 !py-1.5" placeholder="Name, student ID or card UID" aria-label="Search name, student ID or card UID" value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
            <div>
              <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Unregistered cards</p>
              <div className="grid grid-cols-[repeat(auto-fill,minmax(10.5rem,1fr))] gap-3">
                {UNKNOWN_CARDS.map((card) => (
                  <RfidCardArt
                    key={card.uid}
                    uid={card.uid}
                    title={card.title}
                    subtitle={card.subtitle}
                    department="Cyprus campus · General"
                    registered={false}
                    selected={selectedUid === card.uid}
                    dragging={draggingUid === card.uid}
                    onSelect={setSelectedUid}
                    onDragStart={setDraggingUid}
                    onDragEnd={() => setDraggingUid("")}
                  />
                ))}
              </div>
            </div>
            <div>
              <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Student cards ({cards.length})</p>
              {cards.length === 0 && <p className="rounded-xl border border-dashed border-slate-300 p-4 text-center text-xs text-slate-500">No active cards yet. Add a student with a card on the Students page.</p>}
              <div className="grid grid-cols-[repeat(auto-fill,minmax(10.5rem,1fr))] gap-3">
                {cards.map((card) => (
                  <RfidCardArt
                    key={card.id}
                    uid={card.card_uid}
                    title={card.student_name}
                    subtitle={card.student_number || "Registered student"}
                    studentId={card.student_id}
                    department={catalog.departments[card.student_id] || ""}
                    faceEnrolled={card.face_enrolled}
                    registered
                    selected={selectedUid === card.card_uid}
                    dragging={draggingUid === card.card_uid}
                    onSelect={setSelectedUid}
                    onDragStart={setDraggingUid}
                    onDragEnd={() => setDraggingUid("")}
                  />
                ))}
              </div>
            </div>
          </div>
          {looksLikeUid && cards.length === 0 && !UNKNOWN_CARDS.some((card) => card.uid === needle.toUpperCase()) && (
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-zinc-100 px-3 py-2 text-sm">
              <span className="text-zinc-600">No card has this UID. Present it anyway?</span>
              <Button type="button" tone="quiet" disabled={busy || !admin} onClick={() => { const uid = needle.toUpperCase(); setSearch(""); scan(uid); }}>Scan UID {needle.toUpperCase()}</Button>
            </div>
          )}
        </section>

        <section className="flex min-h-0 min-w-0 flex-col gap-3 lg:overflow-y-auto lg:pr-1">
          <div className="rounded-2xl border border-slate-800/10 bg-gradient-to-b from-slate-100 to-slate-200 p-3 shadow-inner">
            <RfidReader
              phase={phase}
              displayMessage={result?.display_message}
              cameraIn={cameraIn}
              led={led}
              busy={busy}
              hasSelection={Boolean(selectedUid) && admin}
              onDropCard={(uid) => { setDraggingUid(""); if (admin) scan(uid); else setError("Only an administrator can run the simulated scan."); }}
              onTapSelected={() => scan(selectedUid)}
              deviceLabel={selectedDevice ? `${selectedDevice.device_id}` : "no device"}
            />
            <div className="mx-auto mt-2 max-w-xl">
              <Field label="Simulation device in the room">
                <SelectInput className="!py-1" value={deviceId} onChange={(event) => { setDeviceId(event.target.value); setPhase("READY"); }} required>
                  <option value="">Select</option>
                  {simDevices.map((device) => (
                    <option key={device.id} value={device.device_id}>
                      {device.device_id} · {device.name} · {device.classroom_name || "no room"} · simulation
                    </option>
                  ))}
                </SelectInput>
              </Field>
              {deviceRoomMismatch && <p className="mt-1 text-xs text-amber-800">This device is not in the open lesson&apos;s room, so the scan will not use that lesson.</p>}
              {!admin && <p className="mt-1 text-xs text-slate-600">Only an administrator can run the simulated scan.</p>}
            </div>
          </div>

          {student && (
            <div className="flex items-center gap-4 rounded-2xl border border-zinc-300 bg-gradient-to-br from-zinc-50 to-zinc-200 p-3 text-sm shadow-sm" data-testid="scanned-student">
              <div className="h-28 w-[5.4rem] shrink-0 overflow-hidden rounded-lg border border-zinc-400 bg-zinc-100 text-3xl sm:h-32 sm:w-24">
                <Avatar studentId={photoStudentId} name={student.student_name} square fill className="!h-full !w-full !rounded-none !shadow-none !ring-0" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-zinc-500">Student photo on file</p>
                <p className="truncate text-lg font-bold uppercase leading-tight text-zinc-900" dir="ltr">{student.student_name}</p>
                <p className="truncate text-zinc-600" dir="ltr">{student.student_number}</p>
                <p className="truncate text-zinc-600" dir="ltr">
                  <CodeName code={student.school_class_code} name={student.school_class_name || "Class"} />
                  {" · "}
                  {student.course_name || "Course"}
                  {" · "}
                  {student.room_name || student.classroom_name || "Room"}
                </p>
                <div className="mt-1.5 flex flex-wrap gap-1.5 text-[11px]">
                  <span className={`rounded-full px-2 py-0.5 font-medium ${student.face_enrolled ? "bg-emerald-100 text-emerald-900" : "bg-amber-100 text-amber-950"}`}>{student.face_enrolled ? "Face on file" : "No enrolled face"}</span>
                  <span className={`rounded-full px-2 py-0.5 font-medium ${student.enrolled === true ? "bg-emerald-100 text-emerald-900" : student.enrolled === false ? "bg-rose-100 text-rose-900" : "bg-zinc-200 text-zinc-700"}`}>
                    {student.enrolled === true ? "Enrolled in the open class and course" : student.enrolled === false ? "Not enrolled in the open class and course" : "Enrollment reported when a lesson is open"}
                  </span>
                </div>
              </div>
            </div>
          )}

          {!result && !student && (
            <div className="flex flex-1 items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white/60 p-6 text-center text-sm text-slate-500">
              <div>
                <p className="text-base font-medium text-slate-700">Waiting for a card</p>
                <p className="mt-1">Drag a card from the wallet onto the reader. The camera opens by itself 3 seconds after a registered, enrolled student is accepted.</p>
              </div>
            </div>
          )}

          {attemptNotice && (
            <div role="status" aria-live="polite" className={`flex items-start gap-3 rounded-2xl border p-4 shadow-sm ${noticeTone[attemptNotice.kind]}`}>
              <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-base font-bold text-white ${noticeIconTone[attemptNotice.kind]}`} aria-hidden="true">{noticeIcon[attemptNotice.kind]}</span>
              <div>
                <p className="text-base font-semibold">{attemptNotice.title}</p>
                <p className="mt-0.5 text-sm">{attemptNotice.text}{cameraIn !== null && <> Camera starts in {cameraIn}…</>}</p>
              </div>
            </div>
          )}

          {result && (
            <section className="space-y-2 rounded-2xl border border-[#e6dfd2] bg-white p-3 text-sm shadow-sm">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm font-semibold">Result</h2>
                <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${badgeClass(result.result_code)}`}>{result.result_code}</span>
                <span className="text-xs text-slate-500">attendance_created {result.attendance_created ? "true" : "false"}</span>
              </div>
              <p className="text-slate-900">{explainResult(result.result_code, result.display_message)}</p>
              <Banner kind={result.attendance_created && result.result_code === "FACE_VERIFIED" ? "success" : "info"}>
                {result.attendance_created && result.result_code === "FACE_VERIFIED"
                  ? "Attendance was saved for the student on this card."
                  : "No attendance record was saved."}
              </Banner>
              <details className="text-xs text-slate-600">
                <summary className="cursor-pointer font-medium text-slate-700">Technical details</summary>
                <p className="mt-1">Hub state {phase}. {HUB_PHASE_TEXT[phase]}</p>
                <p dir="ltr">{result.school_class_code || "Class"} · {result.course_name || "Course"} · {result.room_name || "Room"} · {result.program_name || "No program"}</p>
                {result.program_note && !/no single program/i.test(result.program_note) ? <p>{result.program_note}</p> : null}
                <p>
                  Verification session {result.session_id || "none"} · scanned_at {result.scanned_at || "not returned"} (server UTC; shown in {zone})
                  {result.face_verification_required ? " · face verification required" : ""}
                  {result.image_required ? " · image still required" : ""}
                </p>
              </details>
            </section>
          )}
        </section>
      </div>

      {cameraOpen && result?.result_code === "VERIFICATION_PENDING" && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-950/70 p-0 backdrop-blur-sm sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-label="Face check">
          <div className="max-h-[100dvh] w-full max-w-2xl overflow-y-auto rounded-t-3xl bg-white p-4 shadow-2xl sm:rounded-3xl sm:p-5">
            <div className="mb-3 flex items-center gap-3">
              <div className="h-14 w-12 shrink-0 overflow-hidden rounded-md border border-zinc-300 text-xl">
                <Avatar studentId={photoStudentId} name={student?.student_name} square fill className="!h-full !w-full !rounded-none !shadow-none !ring-0" />
              </div>
              <div className="min-w-0">
                <h2 className="text-base font-semibold">3. Laptop camera</h2>
                <p className="truncate text-sm text-slate-600" dir="ltr">{student?.student_name} {student?.student_number ? `· ${student.student_number}` : ""}</p>
              </div>
            </div>
            {student?.face_enrolled === false && (
              <div className="mb-2"><Banner kind="info">This student has no enrolled face. The picture will be checked and will not match.</Banner></div>
            )}
            <WebcamCapture compact autoStart onCapture={verifyBlob} onClose={() => setCameraOpen(false)} onPhase={setPhase} />
          </div>
        </div>
      )}

      {sessionsOpen && (
        <Modal title="Lessons" onClose={() => setSessionsOpen(false)}>
          <div className="space-y-4 text-sm">
            <p className="text-slate-600">A timetable lesson opens by itself when it starts and closes when it ends. A teacher or administrator can stop it at any time and reopen it until the lesson time is over.</p>
            {openSessions.length > 0 && (
              <div>
                <h3 className="mb-1 font-semibold">Open now</h3>
                <ul className="space-y-1.5">
                  {openSessions.map((session) => (
                    <li key={session.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-emerald-50 px-3 py-2">
                      <span dir="ltr"><CodeName code={session.school_class_code} name={session.school_class_name} /> · {session.course_name} · {session.classroom_name}</span>
                      <Button type="button" tone="quiet" onClick={() => { setActive(session); const d = deviceForSession(session, catalog.devices); if (d) setDeviceId(d.device_id); setSessionsOpen(false); }}>Use this lesson</Button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {stopped.length > 0 && (
              <div>
                <h3 className="mb-1 font-semibold">Stopped, can be reopened</h3>
                <ul className="space-y-1.5">
                  {stopped.map((session) => (
                    <li key={session.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2">
                      <span dir="ltr"><CodeName code={session.school_class_code} name={session.school_class_name} /> · {session.course_name}</span>
                      <Button type="button" tone="quiet" onClick={() => reopenSession(session.id)}>Reopen</Button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <form onSubmit={startManual} className="grid gap-3 border-t border-slate-100 pt-3">
              <h3 className="font-semibold">Start a lesson manually</h3>
              <Field label="Class code">
                <SelectInput value={manual.school_class_id} onChange={(event) => setManual({ ...manual, school_class_id: event.target.value })} required>
                  <option value="">Select</option>
                  {catalog.classes.map((item) => (<option key={item.id} value={item.id}>{classLabel(item)}</option>))}
                </SelectInput>
              </Field>
              <Field label="Course">
                <SelectInput value={manual.course_id} onChange={(event) => setManual({ ...manual, course_id: event.target.value })} required>
                  <option value="">Select</option>
                  {catalog.courses.map((item) => (<option key={item.id} value={item.id}>{courseLabel(item)}</option>))}
                </SelectInput>
              </Field>
              <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
                {chosenClass ? (chosenClass.room_name ? `Room ${chosenClass.room_name}. The device in that room is used for the scan.` : "This class has no room yet. Type a room name on the class in Academics.") : "The room is the place name on the class."}
              </p>
              {admin && (
                <Field label="Lecturer">
                  <SelectInput value={manual.teacher_user_id} onChange={(event) => setManual({ ...manual, teacher_user_id: event.target.value })}>
                    <option value="">No lecturer on this session</option>
                    {catalog.teachers.map((item) => (<option key={item.id} value={item.id}>{item.full_name}</option>))}
                  </SelectInput>
                </Field>
              )}
              <Field label="Reason">
                <TextInput value={manual.reason} onChange={(event) => setManual({ ...manual, reason: event.target.value })} required minLength={8} placeholder="Testing before the electronics are connected" />
              </Field>
              <div>
                <Button type="submit">Open manual session</Button>
                <p className="mt-2 text-xs text-slate-500">Opening the session did not mark the class present. It ends 45 minutes after it opens unless it came from the timetable.</p>
              </div>
            </form>
            <p className="text-xs text-slate-500">
              <Link className="text-teal-800 underline" href="/academics">Timetable</Link>
              {" · "}
              <Link className="text-teal-800 underline" href="/devices">Devices</Link>
              {" · "}
              <Link className="text-teal-800 underline" href="/activity">Recent activity</Link>
            </p>
          </div>
        </Modal>
      )}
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

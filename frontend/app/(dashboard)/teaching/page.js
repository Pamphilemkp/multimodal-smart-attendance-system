"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useSession } from "../../../components/Session";
import { Banner, Button, CodeName, Empty, Field, StatusPill, TextInput } from "../../../components/ui";
import { api } from "../../../lib/api";
import { codeNameLabel } from "../../../lib/codes.mjs";
import { badgeClass, explainResult } from "../../../lib/results";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function TeachingPage() {
  const user = useSession();
  const [board, setBoard] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [selected, setSelected] = useState(null);
  const [activity, setActivity] = useState(null);
  const [manual, setManual] = useState({ course_id: "", school_class_id: "", session_date: "", reason: "" });
  const [catalog, setCatalog] = useState({ courses: [], classes: [] });

  async function load() {
    const data = await api("/api/v1/teaching/today");
    setBoard(data);
    return data;
  }

  useEffect(() => {
    let cancelled = false;
    api("/api/v1/teaching/today")
      .then((data) => {
        if (!cancelled) setBoard(data);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });
    Promise.all([
      api("/api/v1/courses?page_size=100&is_active=true"),
      api("/api/v1/school-classes?page_size=100&is_active=true"),
    ])
      .then(([courses, classes]) => {
        if (!cancelled) setCatalog({ courses: courses.items, classes: classes.items });
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  const selectedId = selected?.id;
  const selectedStatus = selected?.status;
  useEffect(() => {
    if (!selectedId || selectedStatus !== "open") return undefined;
    let stop = false;
    async function tick() {
      try {
        const data = await api(`/api/v1/attendance-sessions/${selectedId}/activity`);
        if (!stop) {
          setActivity(data);
          setSelected(data.session);
        }
      } catch (err) {
        if (!stop) setError(err.message);
      }
    }
    tick();
    const timer = setInterval(tick, 3000);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, [selectedId, selectedStatus]);

  async function start(entry) {
    setError("");
    try {
      const session = await api("/api/v1/attendance-sessions/open", {
        method: "POST",
        body: { timetable_entry_id: entry.id },
      });
      setNotice(`${session.course_name} is open. Nobody is marked present until a face check succeeds.`);
      setSelected(session);
      setActivity(await api(`/api/v1/attendance-sessions/${session.id}/activity`));
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function startManual(event) {
    event.preventDefault();
    setError("");
    try {
      const chosen = catalog.classes.find((item) => String(item.id) === String(manual.school_class_id));
      if (!chosen?.room_name) {
        setError("Add a room name on this class before opening a session.");
        return;
      }
      const session = await api("/api/v1/attendance-sessions/open", {
        method: "POST",
        body: {
          course_id: Number(manual.course_id),
          school_class_id: Number(manual.school_class_id),
          manual_reason: manual.reason,
          ...(manual.session_date ? { session_date: manual.session_date } : {}),
        },
      });
      setNotice("Manual session opened and audited. Students are not marked present.");
      setSelected(session);
      setManual({ course_id: "", school_class_id: "", session_date: "", reason: "" });
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function endSession() {
    if (!selected) return;
    setError("");
    try {
      const session = await api(`/api/v1/attendance-sessions/${selected.id}/close`, { method: "POST" });
      setSelected(session);
      setNotice("Attendance session closed.");
      setActivity(await api(`/api/v1/attendance-sessions/${session.id}/activity`));
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!board && !error) return <p className="text-sm text-slate-500">Loading timetable…</p>;

  const today = board?.week?.find((day) => day.date === board.school_today);
  const chosenClass = catalog.classes.find((item) => String(item.id) === String(manual.school_class_id)) || null;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">My classes</h1>
        <p className="text-sm text-slate-500">
          {board ? `${board.school_today} · ${board.timezone}` : "Campus timetable"} · {user.full_name}
        </p>
      </div>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      {board && board.open_sessions.length > 0 && (
        <section className="rounded-2xl border border-teal-200 bg-teal-50 p-4 text-sm">
          <h2 className="font-semibold">Open now</h2>
          <ul className="mt-2 space-y-2">
            {board.open_sessions.map((session) => (
              <li key={session.id} className="flex flex-wrap items-center justify-between gap-2">
                <span dir="ltr">
                  {session.course_name} · <CodeName code={session.school_class_code} name={session.school_class_name} /> · Room {session.classroom_name} · {deviceLine(session)} · {session.present_count} present
                </span>
                <Button type="button" tone="quiet" onClick={() => setSelected(session)}>
                  Monitor
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4">
        <h2 className="font-semibold">Today</h2>
        {today && today.entries.length === 0 && <Empty>No lesson is scheduled for you today.</Empty>}
        {today && today.entries.length > 0 && (
          <ul className="mt-3 space-y-2 text-sm">
            {today.entries.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 px-3 py-2">
                <div>
                  <p className="font-medium">{entry.start_time}–{entry.end_time} · {entry.course_name}</p>
                  <p className="text-slate-500" dir="ltr"><CodeName code={entry.school_class_code} name={entry.school_class_name} /> · Room {entry.classroom_name} · {entry.teacher_name}</p>
                </div>
                <Button type="button" onClick={() => start(entry)}>Start attendance</Button>
              </li>
            ))}
          </ul>
        )}
      </section>
      {board && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4">
          <h2 className="font-semibold">This week</h2>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            {board.week.map((day) => (
              <div key={day.date} className="rounded-xl border border-slate-100 p-3 text-sm">
                <p className="font-medium">{DAYS[day.weekday]} · {day.date}</p>
                {day.entries.length === 0 && <p className="mt-1 text-slate-500">No lessons</p>}
                {day.entries.map((entry) => (
                  <p key={entry.id} className="mt-1 text-slate-700" dir="ltr">
                    {entry.start_time} {entry.course_name || entry.course_code} · <CodeName code={entry.school_class_code} name={entry.school_class_name} /> · Room {entry.classroom_name}
                  </p>
                ))}
              </div>
            ))}
          </div>
        </section>
      )}
      <form onSubmit={startManual} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2">
          <h2 className="md:col-span-2 font-semibold">Manual session</h2>
          <p className="md:col-span-2 text-sm text-slate-500">Outside the timetable. Pick the class and the course. The room and the device follow from the class. A reason is required and the open is audited. Students are not marked present. The laptop camera is on Local testing.</p>
          <Field label="Course">
            <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={manual.course_id} onChange={(event) => setManual({ ...manual, course_id: event.target.value })} required>
              <option value="">Select</option>
              {catalog.courses.map((course) => <option key={course.id} dir="ltr" value={course.id}>{codeNameLabel(course.code, course.name)}</option>)}
            </select>
          </Field>
          <Field label="Class">
            <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={manual.school_class_id} onChange={(event) => setManual({ ...manual, school_class_id: event.target.value })} required>
              <option value="">Select</option>
              {catalog.classes.map((item) => (
                <option key={item.id} dir="ltr" value={item.id}>
                  {codeNameLabel(item.code, item.name)}{item.room_name ? ` · Room ${item.room_name}` : ""}
                </option>
              ))}
            </select>
          </Field>
          <p className="md:col-span-2 text-sm text-slate-600">
            {chosenClass?.room_name
              ? `Room ${chosenClass.room_name}. The device in that room is used for the scan.`
              : "The room is the place name on the class. Add one in Academics if this class does not have it yet."}
          </p>
          <Field label="Date">
            <TextInput type="date" value={manual.session_date} onChange={(event) => setManual({ ...manual, session_date: event.target.value })} />
          </Field>
          <Field label="Reason">
            <TextInput value={manual.reason} onChange={(event) => setManual({ ...manual, reason: event.target.value })} required minLength={8} />
          </Field>
          <div><Button type="submit">Open manual session</Button></div>
        </form>
      {selected && (
        <section className="space-y-3 rounded-2xl border border-[#e6dfd2] bg-white p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-semibold">{selected.course_name}</h2>
              <p className="text-sm text-slate-600" dir="ltr">
                Class <CodeName code={selected.school_class_code} name={selected.school_class_name} /> · Course {selected.course_name} · Room {selected.classroom_name} · {selected.session_date}
              </p>
              <p className="text-sm text-slate-600" dir="ltr">Device in this room: {deviceLine(selected)}</p>
              <p className="text-sm">
                <Link className="text-teal-800" href={`/dev/simulate?session=${selected.id}`}>Continue this session on Local testing</Link>
              </p>
              <p className="text-sm text-slate-500">
                {selected.starts_at_local} – {selected.ends_at_local} · {selected.status} · {selected.activation_mode}
              </p>
            </div>
            {selected.status === "open" && <Button type="button" tone="danger" onClick={endSession}>End attendance</Button>}
          </div>
          {!activity && <p className="text-sm text-slate-500">Loading scans…</p>}
          {activity && activity.verifications.length === 0 && <Empty>No scans yet.</Empty>}
          {activity && activity.verifications.length > 0 && (
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="text-left text-slate-500">
                  <tr><th className="px-2 py-1">Scan time</th><th className="px-2 py-1">Student</th><th className="px-2 py-1">Result</th></tr>
                </thead>
                <tbody>
                  {activity.verifications.map((row) => (
                    <tr key={row.session_id} className="border-t border-slate-100">
                      <td className="px-2 py-1">{row.rfid_scanned_at_local}</td>
                      <td className="px-2 py-1">{row.student_number} · {row.student_name}</td>
                      <td className="px-2 py-1">
                        <span className={`rounded-full px-2 py-0.5 text-xs ${badgeClass(row.result_code)}`}>{row.result_code}</span>
                        <p className="mt-1 text-slate-600">{explainResult(row.result_code, row.result_message)}</p>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {activity && (
            <p className="text-sm text-slate-600">Present records: {activity.attendance.length}. Opening the session did not create them.</p>
          )}
          {activity?.roster && <NotMarked roster={activity.roster} />}
        </section>
      )}
    </div>
  );
}

function NotMarked({ roster }) {
  const missing = roster.not_marked;
  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50/60 p-4" data-testid="not-marked">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-slate-900">Not marked yet</h3>
        <StatusPill tone={missing.length === 0 ? "ok" : "warn"}>{roster.marked} of {roster.expected} marked</StatusPill>
      </div>
      {roster.expected === 0 && <Empty>No student is enrolled in this class and course.</Empty>}
      {roster.expected > 0 && missing.length === 0 && <p className="text-sm text-emerald-800">Everyone enrolled in this lesson is marked.</p>}
      {missing.length > 0 && (
        <ul className="divide-y divide-slate-200 text-sm">
          {missing.map((student) => (
            <li key={student.student_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span className="min-w-0">
                <span className="font-medium text-slate-900">{student.student_name}</span>
                <span className="ml-2 text-xs text-slate-500" dir="ltr">{student.student_number}</span>
              </span>
              <span className="flex flex-wrap items-center gap-1.5">
                {!student.has_card && <StatusPill tone="fail">No card</StatusPill>}
                {!student.has_face && <StatusPill tone="fail">No enrolled face</StatusPill>}
                {student.last_result_code && <StatusPill tone="warn">Tried {student.attempts}x: {student.last_result_code}</StatusPill>}
                {student.has_card && student.has_face && !student.last_result_code && <StatusPill tone="unknown">Has not tapped</StatusPill>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function deviceLine(session) {
  const devices = session.room_devices || [];
  if (devices.length === 0) return "no device in this room";
  return devices.map((device) => `${device.device_id} · ${device.name}`).join(", ");
}

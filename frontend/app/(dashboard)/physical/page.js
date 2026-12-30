"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { badgeClass, explainResult } from "../../../lib/results";
import { Avatar, Banner, Button, Empty, Pager, PageHeader, Panel, Segmented, SelectInput, StatTile, StatusPill, TextInput } from "../../../components/ui";

const DOT = { ok: "bg-emerald-500", warn: "bg-amber-500", fail: "bg-rose-500", unknown: "bg-slate-400" };

function overall(device) {
  if (device.ready_for_attendance) return { tone: "ok", label: "Ready for attendance" };
  if (device.ready_to_communicate) return { tone: "warn", label: "Connected, no open lesson" };
  if (device.checks.some((check) => check.key === "board" && check.state === "ok")) return { tone: "warn", label: "Partly ready" };
  return { tone: "fail", label: "Not connected" };
}

const TONE_RING = {
  ok: "border-emerald-200 bg-emerald-50/60",
  warn: "border-amber-200 bg-amber-50/60",
  fail: "border-rose-200 bg-rose-50/60",
  unknown: "border-slate-200 bg-slate-50",
};
const STATE_WORD = { ok: "OK", warn: "Check", fail: "Problem", unknown: "Not proven" };

function Chip({ icon, title, sub, state }) {
  return (
    <div className={`flex min-w-0 flex-1 basis-28 flex-col items-center rounded-2xl border px-2 py-3 text-center ${TONE_RING[state] || TONE_RING.unknown}`}>
      <span className="text-xl" aria-hidden="true">{icon}</span>
      <span className="mt-1 text-sm font-semibold text-slate-900">{title}</span>
      <span className="text-xs text-slate-500">{sub}</span>
      <span className="mt-1.5 flex items-center gap-1 text-xs font-medium text-slate-700">
        <span className={`h-2 w-2 rounded-full ${DOT[state] || DOT.unknown}`} aria-hidden="true" />
        {STATE_WORD[state] || STATE_WORD.unknown}
      </span>
    </div>
  );
}

function Link2({ state }) {
  const color = { ok: "bg-emerald-400", fail: "bg-rose-400", warn: "bg-amber-400", unknown: "bg-slate-300" }[state] || "bg-slate-300";
  return <span className={`mx-0.5 hidden h-0.5 w-5 shrink-0 self-center rounded sm:block ${color}`} aria-hidden="true" />;
}

function stateOf(device, group, key) {
  return device[group].checks.find((check) => check.key === key)?.state || "unknown";
}

function Pipeline({ device }) {
  const reader = stateOf(device, "arduino", "tap");
  const wires = stateOf(device, "arduino", "link");
  const wifi = stateOf(device, "esp32", "board");
  const cam = stateOf(device, "esp32", "camera");
  return (
    <div className="flex flex-wrap items-stretch gap-2 sm:flex-nowrap sm:gap-0" aria-label="Signal path from the card reader to the server">
      <Chip icon="💳" title="Arduino" sub="Reader + screen" state={device.arduino.state} />
      <Link2 state={wires} />
      <Chip icon="📶" title="ESP32" sub="Wi-Fi + camera" state={device.esp32.state} />
      <Link2 state={wifi} />
      <Chip icon="🖥️" title="Server" sub="This dashboard" state={device.server.state} />
      <span className="sr-only">Reader {reader}, wires {wires}, camera {cam}</span>
    </div>
  );
}

function CheckList({ checks }) {
  return (
    <ul className="space-y-2.5 text-sm">
      {checks.map((check) => (
        <li key={check.key} className="flex items-start gap-2.5">
          <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${DOT[check.state] || DOT.unknown}`} aria-hidden="true" />
          <span className="min-w-0">
            <span className="font-medium text-slate-800">{check.label}</span>
            <span className="block break-words text-slate-500">{check.detail}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function BoardPanel({ title, subtitle, group }) {
  const tone = { ok: "ok", warn: "warn", fail: "fail", unknown: "unknown" }[group.state] || "unknown";
  return (
    <div className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 className="font-semibold text-slate-900">{title}</h4>
          <p className="text-xs text-slate-500">{subtitle}</p>
        </div>
        <StatusPill tone={tone}>{STATE_WORD[group.state]}</StatusPill>
      </div>
      <CheckList checks={group.checks} />
    </div>
  );
}

const FIX_LINK = { config: "#config", wiring: "#wiring", upload: "#upload", device: "#device" };

function LessonPanel({ device, courses, onChanged }) {
  const [course, setCourse] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState("");

  async function start(event) {
    event.preventDefault();
    setBusy(true);
    setFailure("");
    try {
      await api("/api/v1/attendance-sessions/open", {
        method: "POST",
        body: { course_id: Number(course), school_class_id: device.school_class_id, manual_reason: "Physical board test from the dashboard" },
      });
      setMessage("Lesson opened. Students are not marked present yet: tap a card.");
      setCourse("");
      await onChanged();
    } catch (err) {
      setFailure(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function stop(id) {
    setBusy(true);
    setFailure("");
    try {
      await api(`/api/v1/attendance-sessions/${id}/close`, { method: "POST" });
      setMessage("Lesson closed.");
      await onChanged();
    } catch (err) {
      setFailure(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-4 rounded-2xl border border-slate-200 bg-white p-4 text-sm" data-testid="lesson-panel">
      <h4 className="font-semibold text-slate-900">Lesson for this device</h4>
      {device.open_sessions.length > 0 ? (
        <ul className="mt-2 space-y-2">
          {device.open_sessions.map((lesson) => (
            <li key={lesson.id} className="flex flex-wrap items-center justify-between gap-2">
              <span><StatusPill tone="ok">Open</StatusPill> <span className="ml-2 font-medium text-slate-900">{lesson.course_code} {lesson.course_name}</span></span>
              <span className="flex gap-2">
                <Link className="rounded-lg border border-slate-300 px-3 py-1.5 text-slate-800 hover:bg-slate-50" href="/teaching">Monitor</Link>
                <Button tone="quiet" disabled={busy} onClick={() => stop(lesson.id)}>Close lesson</Button>
              </span>
            </li>
          ))}
        </ul>
      ) : !device.school_class_id ? (
        <p className="mt-2 text-slate-600">This device has no class yet. Choose one on the <Link className="text-teal-800 underline" href="/devices">Devices page</Link> (Edit), then you can open a lesson here.</p>
      ) : (
        <form onSubmit={start} className="mt-2 flex flex-wrap items-end gap-2">
          <label className="min-w-[14rem] flex-1">
            <span className="mb-1 block text-xs font-medium text-slate-600">Course for class {device.school_class_name || device.school_class_id}</span>
            <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={course} onChange={(event) => setCourse(event.target.value)} required>
              <option value="">Choose the course</option>
              {courses.map((item) => <option key={item.id} value={item.id}>{item.code} · {item.name}</option>)}
            </select>
          </label>
          <Button type="submit" disabled={busy || !course}>Open a lesson now</Button>
        </form>
      )}
      {message && <p className="mt-2 text-emerald-800">{message}</p>}
      {failure && <p className="mt-2 text-rose-700">{failure}</p>}
      <p className="mt-2 text-xs text-slate-500">The student must be enrolled in that class and course. Opening a lesson never marks anyone present.</p>
    </div>
  );
}

function DeviceCard({ device, courses, onChanged }) {
  const state = overall(device);
  return (
    <Panel>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <StatusPill tone={state.tone}>{state.label}</StatusPill>
          <h3 className="text-lg font-semibold leading-snug text-slate-900">{device.name}</h3>
          <p className="break-words text-xs text-slate-500" dir="ltr">
            {device.device_id}
            {device.classroom_name ? ` · Room ${device.classroom_name}` : ""}
            {device.school_class_code ? ` · ${device.school_class_code}` : ""}
            {device.firmware ? ` · firmware ${device.firmware}` : ""}
          </p>
        </div>
      </div>
      <Pipeline device={device} />
      <div className={`mt-4 rounded-2xl border px-4 py-3 text-sm ${TONE_RING[state.tone === "ok" ? "ok" : state.tone] || TONE_RING.unknown}`} data-testid="next-step">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">What to do now</p>
        <p className="mt-1 text-slate-800">{device.next_step}</p>
        {FIX_LINK[device.next_step_at] && (
          <p className="mt-2"><Link className="font-medium text-teal-800 underline" href={`/physical/setup${FIX_LINK[device.next_step_at]}`}>Show me how to fix this</Link></p>
        )}
      </div>
      <LessonPanel device={device} courses={courses} onChanged={onChanged} />
      <div className="mt-4 grid gap-4 lg:grid-cols-2 2xl:grid-cols-3">
        <BoardPanel title="Arduino" subtitle="Card reader, LCD, buzzer" group={device.arduino} />
        <BoardPanel title="ESP32" subtitle="Wi-Fi, camera, talks to the server" group={device.esp32} />
        <div className="lg:col-span-2 2xl:col-span-1">
          <BoardPanel title="Dashboard setup" subtitle="Device record, room, lesson" group={device.server} />
        </div>
      </div>
    </Panel>
  );
}

function PowerOnGuide() {
  const steps = [
    ["Start the server", "Run it with --host 0.0.0.0 so the ESP32 can reach your laptop. The laptop and the ESP32 must be on the same Wi-Fi."],
    ["Power the Arduino first", "Its LCD must say Attendance Ready. Rows 3 and 4 show ESP32, WiFi, Server and Camera once the ESP32 is on."],
    ["Power the ESP32 and wait about 30 seconds", "It joins Wi-Fi, starts the camera and sends its first heartbeat. Its card above must turn green."],
    ["Open a lesson", "My classes, then Start. Without an open lesson every card is refused with 'No open session'."],
    ["Tap a registered card", "The tap appears in the log below within a few seconds. The first photo proves the camera."],
  ];
  return (
    <Panel>
      <details className="group" data-testid="power-on-guide">
        <summary className="cursor-pointer list-none text-base font-semibold text-slate-900">
          Every time you plug the device in <span className="ml-1 text-sm font-normal text-teal-800 group-open:hidden">(show the 5 steps)</span>
        </summary>
        <ol className="mt-3 space-y-3 text-sm">
          {steps.map(([head, body], index) => (
            <li key={head} className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-teal-700 text-xs font-semibold text-white">{index + 1}</span>
              <span><span className="font-medium text-slate-900">{head}.</span> <span className="text-slate-600">{body}</span></span>
            </li>
          ))}
        </ol>
        <p className="mt-3 text-xs text-slate-500">
          First time? Follow the <Link className="text-teal-800 underline" href="/physical/setup">Physical setup</Link> page: wiring diagram, both upload options, and the exact lines for config.h. Still stuck? Open the Serial Monitor at 115200 for each board and read the lines starting with Status, From Arduino, Server answer. physical/README.md (sections 5 and 6) has the wire test and a table of every message.
        </p>
      </details>
    </Panel>
  );
}

function ScanStudent({ row }) {
  if (!row.known) {
    return (
      <div className="flex items-center gap-2">
        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-rose-100 text-sm font-semibold text-rose-700" aria-hidden="true">?</span>
        <div>
          <p className="font-medium text-rose-800">Unknown card</p>
          <p className="text-xs text-slate-500">Not assigned to an active student</p>
        </div>
      </div>
    );
  }
  return (
    <div className="flex items-center gap-2">
      <Avatar studentId={row.student_id} name={row.student_name} size={36} />
      <div className="min-w-0">
        <p className="truncate font-medium text-slate-900">{row.student_name}</p>
        <p className="text-xs text-slate-500" dir="ltr">{row.student_number}</p>
      </div>
    </div>
  );
}

function Result({ row }) {
  return (
    <div>
      <span className={`rounded-full px-2 py-0.5 text-xs ${badgeClass(row.result_code)}`}>{row.result_code || "—"}</span>
      <p className="mt-1 text-xs text-slate-600">{explainResult(row.result_code, row.result_message)}</p>
    </div>
  );
}

export default function PhysicalLogPage() {
  const [ready, setReady] = useState(null);
  const [summary, setSummary] = useState(null);
  const [log, setLog] = useState(null);
  const [filters, setFilters] = useState({ device_id: "", known: "", on_date: "" });
  const [page, setPage] = useState(1);
  const [live, setLive] = useState(true);
  const [updated, setUpdated] = useState("");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");
  const [courses, setCourses] = useState([]);

  const load = useCallback(async () => {
    const params = new URLSearchParams({ source: "physical", page: String(page), page_size: "20" });
    Object.entries(filters).forEach(([key, value]) => value && params.set(key, value));
    try {
      const [r, s, l] = await Promise.all([
        api("/api/v1/physical/readiness"),
        api("/api/v1/physical/summary"),
        api(`/api/v1/physical/scans?${params.toString()}`),
      ]);
      setReady(r.devices);
      setSummary(s);
      setLog(l);
      setUpdated(new Date().toLocaleTimeString());
      setError("");
    } catch (err) {
      setError(err.message);
    }
  }, [filters, page]);

  useEffect(() => {
    api("/api/v1/courses?page_size=100&is_active=true").then((data) => setCourses(data.items)).catch(() => {});
  }, []);

  useEffect(() => {
    const first = setTimeout(load, 0);
    return () => clearTimeout(first);
  }, [load]);

  useEffect(() => {
    if (!live) return undefined;
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [live, load]);

  async function copy(uid) {
    try {
      await navigator.clipboard.writeText(uid);
      setCopied(uid);
      setTimeout(() => setCopied(""), 1500);
    } catch {
      setCopied("");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Physical log"
        subtitle="Taps from the real card reader and camera board. Laptop simulator taps are never listed here."
        actions={
          <>
            <StatusPill tone={live ? "ok" : "unknown"}>
              <span className={`h-2 w-2 rounded-full ${live ? "live-dot bg-emerald-500" : "bg-slate-400"}`} aria-hidden="true" />
              {live ? "Live" : "Paused"}{updated ? ` · ${updated}` : ""}
            </StatusPill>
            <Button tone="quiet" onClick={() => setLive((value) => !value)}>{live ? "Pause" : "Resume"}</Button>
            <Button tone="quiet" onClick={load}>Refresh</Button>
          </>
        }
      />
      <Banner>{error}</Banner>

      <section aria-label="Device readiness" className="space-y-3">
        <h2 className="text-lg font-semibold text-slate-900">Is the board ready?</h2>
        <PowerOnGuide />
        {ready && ready.length === 0 && (
          <Empty>
            No physical device yet. Create one on the <Link className="text-teal-800 underline" href="/devices">Devices page</Link> with Mode set to Physical device.
          </Empty>
        )}
        {ready && ready.length > 0 && (
          <div className="grid gap-4">
            {ready.map((device) => <DeviceCard key={device.device_id} device={device} courses={courses} onChanged={load} />)}
          </div>
        )}
        <p className="text-xs text-slate-500">
          The server only talks to the ESP32. It judges the Arduino from what the ESP32 reports: the Arduino sends it a signal every 3 seconds and the ESP32 passes the result on with its heartbeat every 30 seconds, so this page can be up to 30 seconds behind the LCD. The camera is only proven by the first photo that reaches the server.
        </p>
      </section>

      {summary && (
        <section aria-label="Today" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile label="Taps today" value={summary.scans} tone="teal" />
          <StatTile label="Known cards" value={summary.known} tone="emerald" />
          <StatTile label="Unknown cards" value={summary.unknown} tone="rose" />
          <StatTile label="Attendance marked" value={summary.attendance_marked} tone="amber" />
        </section>
      )}

      <section aria-label="Scan log" className="space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <h2 className="mr-auto text-lg font-semibold text-slate-900">Scan log</h2>
          <div className="w-44">
            <SelectInput aria-label="Device" value={filters.device_id} onChange={(event) => { setPage(1); setFilters({ ...filters, device_id: event.target.value }); }}>
              <option value="">All devices</option>
              {(ready || []).map((device) => <option key={device.device_id} value={device.device_id}>{device.name}</option>)}
            </SelectInput>
          </div>
          <div className="w-40">
            <TextInput type="date" aria-label="Date" value={filters.on_date} onChange={(event) => { setPage(1); setFilters({ ...filters, on_date: event.target.value }); }} />
          </div>
          <Segmented
            label="Card"
            value={filters.known}
            onChange={(value) => { setPage(1); setFilters({ ...filters, known: value }); }}
            options={[{ value: "", label: "All" }, { value: "known", label: "Known" }, { value: "unknown", label: "Unknown" }]}
          />
        </div>
        {log && log.items.length === 0 && <Empty>No physical taps for this filter yet. Tap a card on the board and this list updates by itself.</Empty>}
        {log && log.items.length > 0 && (
          <>
            <div className="hidden overflow-hidden rounded-2xl border border-[#e6dfd2] bg-white shadow-sm md:block">
              <table className="min-w-full text-sm" data-testid="physical-table">
                <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr><th className="px-4 py-3">Time</th><th className="px-4 py-3">Device</th><th className="px-4 py-3">Card UID</th><th className="px-4 py-3">Student</th><th className="px-4 py-3">Result</th><th className="px-4 py-3">Attendance</th></tr>
                </thead>
                <tbody>
                  {log.items.map((row) => (
                    <tr key={row.id} className="border-t border-slate-100 align-top">
                      <td className="whitespace-nowrap px-4 py-3">{row.scanned_at_local}</td>
                      <td className="px-4 py-3"><span dir="ltr">{row.device_name}</span></td>
                      <td className="px-4 py-3">
                        {row.card_uid ? (
                          <button type="button" onClick={() => copy(row.card_uid)} className="rounded-md bg-slate-100 px-2 py-1 font-mono text-xs hover:bg-slate-200" title="Copy the UID" dir="ltr">
                            {copied === row.card_uid ? "copied" : row.card_uid}
                          </button>
                        ) : "—"}
                      </td>
                      <td className="px-4 py-3"><ScanStudent row={row} /></td>
                      <td className="px-4 py-3"><Result row={row} /></td>
                      <td className="px-4 py-3">{row.attendance_created ? <StatusPill tone="ok">Marked</StatusPill> : <StatusPill tone="unknown">Not marked</StatusPill>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <ul className="space-y-3 md:hidden" data-testid="physical-cards">
              {log.items.map((row) => (
                <li key={row.id} className="rounded-2xl border border-[#e6dfd2] bg-white p-4 shadow-sm">
                  <div className="flex items-start justify-between gap-3">
                    <ScanStudent row={row} />
                    {row.attendance_created ? <StatusPill tone="ok">Marked</StatusPill> : <StatusPill tone="unknown">Not marked</StatusPill>}
                  </div>
                  <div className="mt-3"><Result row={row} /></div>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                    <span>{row.scanned_at_local} · <span dir="ltr">{row.device_name}</span></span>
                    {row.card_uid && (
                      <button type="button" onClick={() => copy(row.card_uid)} className="rounded-md bg-slate-100 px-2 py-1 font-mono hover:bg-slate-200" dir="ltr">
                        {copied === row.card_uid ? "copied" : row.card_uid}
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
            <Pager page={log.page} pages={log.pages} total={log.total} label="taps" onPage={setPage} />
          </>
        )}
        <p className="text-xs text-slate-500">
          To give an unknown card to a student: tap the UID to copy it, then open Students, the student, RFID card, paste it in Card UID and click Assign card.
        </p>
      </section>
    </div>
  );
}

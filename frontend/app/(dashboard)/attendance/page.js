"use client";

import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { RESULT_HELP, badgeClass } from "../../../lib/results";
import { useSession } from "../../../components/Session";
import Link from "next/link";
import { Banner, Button, Empty, Field, Modal, Pager, PageHeader, Segmented, StatusPill, TextInput } from "../../../components/ui";

export default function AttendancePage() {
  const user = useSession();
  const [filters, setFilters] = useState({
    on_date: "",
    student_id: "",
    classroom_id: "",
    device_id: "",
    method: "",
    course_id: "",
    school_class_id: "",
    status: "",
    teacher_user_id: "",
    source: "physical",
  });
  const [rows, setRows] = useState(null);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [correction, setCorrection] = useState(null);
  const [reason, setReason] = useState("");
  const [nextStatus, setNextStatus] = useState("excused");

  async function load(next = filters, pageNo = 1) {
    const params = new URLSearchParams();
    params.set("page_size", "20");
    params.set("page", String(pageNo));
    Object.entries(next).forEach(([key, value]) => {
      if (value) params.set(key, value);
    });
    const [page, today] = await Promise.all([
      api(`/api/v1/attendance?${params.toString()}`),
      api("/api/v1/attendance/summary/today"),
    ]);
    setRows(page);
    setSummary(today);
    if (!next.on_date) setFilters((current) => ({ ...current, on_date: today.date }));
  }

  useEffect(() => {
    Promise.all([api("/api/v1/attendance?source=physical"), api("/api/v1/attendance/summary/today")])
      .then(([page, today]) => {
        setRows(page);
        setSummary(today);
        setFilters((current) => (current.on_date ? current : { ...current, on_date: today.date }));
      })
      .catch((err) => setError(err.message));
  }, []);

  return (
    <div className="space-y-4">
      <PageHeader
        title="Attendance"
        subtitle="Times are shown in the campus timezone. Failures are not attendance rows. Physical board records and simulator records are kept apart."
        actions={<Link className="rounded-lg bg-white px-3 py-2 text-sm font-medium text-teal-900 ring-1 ring-slate-300 hover:bg-slate-50" href="/physical">Open physical log</Link>}
      />
      <Segmented
        label="Source"
        value={filters.source}
        onChange={(source) => {
          const next = { ...filters, source };
          setFilters(next);
          load(next).catch((err) => setError(err.message));
        }}
        options={[
          { value: "physical", label: "Physical device" },
          { value: "simulation", label: "Simulation" },
          { value: "manual", label: "Manual" },
          { value: "", label: "All" },
        ]}
      />
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      {summary && (
        <p className="text-sm text-slate-600">
          {summary.date} ({summary.timezone}): {summary.verified_count} face-verified, {summary.manual_count} manual, {summary.late_count} late, {summary.failed_attempts} failed attempts.
        </p>
      )}
      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 shadow-sm sm:grid-cols-2 md:grid-cols-5"
        onSubmit={(event) => {
          event.preventDefault();
          load().catch((err) => setError(err.message));
        }}
      >
        <Field label="Date"><TextInput type="date" value={filters.on_date} onChange={(event) => setFilters({ ...filters, on_date: event.target.value })} /></Field>
        <Field label="Student id"><TextInput value={filters.student_id} onChange={(event) => setFilters({ ...filters, student_id: event.target.value })} /></Field>
        <Field label="Room id"><TextInput value={filters.classroom_id} onChange={(event) => setFilters({ ...filters, classroom_id: event.target.value })} /></Field>
        <Field label="Device id"><TextInput value={filters.device_id} onChange={(event) => setFilters({ ...filters, device_id: event.target.value })} /></Field>
        <Field label="Method">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={filters.method} onChange={(event) => setFilters({ ...filters, method: event.target.value })}>
            <option value="">Any</option>
            <option value="rfid_face">RFID + face</option>
            <option value="manual_override">Manual override</option>
          </select>
        </Field>
        <Field label="Course id"><TextInput value={filters.course_id} onChange={(event) => setFilters({ ...filters, course_id: event.target.value })} /></Field>
        <Field label="Class id"><TextInput value={filters.school_class_id} onChange={(event) => setFilters({ ...filters, school_class_id: event.target.value })} /></Field>
        <Field label="Teacher id"><TextInput value={filters.teacher_user_id} onChange={(event) => setFilters({ ...filters, teacher_user_id: event.target.value })} /></Field>
        <Field label="Status">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={filters.status} onChange={(event) => setFilters({ ...filters, status: event.target.value })}>
            <option value="">Any</option>
            <option value="present">Present</option>
            <option value="late">Late</option>
            <option value="absent">Absent</option>
            <option value="excused">Excused</option>
          </select>
        </Field>
        <div className="sm:col-span-2 md:col-span-5"><Button type="submit" tone="quiet">Apply filters</Button></div>
      </form>
      <div className="grid gap-2 md:grid-cols-2">
        {Object.entries(RESULT_HELP).slice(0, 4).map(([code, text]) => (
          <p key={code} className="text-xs text-slate-500"><span className={`mr-2 rounded-full px-2 py-0.5 ${badgeClass(code)}`}>{code}</span>{text}</p>
        ))}
      </div>
      {rows && rows.items.length === 0 && (
        <Empty>
          {filters.source === "physical" ? "No attendance from the physical board for this filter yet. Simulator records are under the Simulation tab." : "No attendance records for this filter."}
        </Empty>
      )}
      {rows && rows.items.length > 0 && (
        <div className="hidden overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white shadow-sm md:block">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr><th className="px-3 py-2">Source</th><th className="px-3 py-2">RFID time</th><th className="px-3 py-2">Verified</th><th className="px-3 py-2">Student</th><th className="px-3 py-2">Room</th><th className="px-3 py-2">Status</th><th className="px-3 py-2">Method</th><th /></tr>
            </thead>
            <tbody>
              {rows.items.map((row) => (
                <tr key={row.id} className="border-t border-slate-100">
                  <td className="px-3 py-2"><StatusPill tone={row.source}>{row.source}</StatusPill></td>
                  <td className="px-3 py-2">{row.rfid_scanned_at_local || row.attendance_time_local}</td>
                  <td className="px-3 py-2">{row.verified_at_local || "—"}</td>
                  <td className="px-3 py-2">{row.student_number} · {row.student_name}</td>
                  <td className="px-3 py-2" dir="ltr">{row.classroom_name}</td>
                  <td className="px-3 py-2">{row.status}</td>
                  <td className="px-3 py-2">{row.verification_method}</td>
                  <td className="px-3 py-2 text-right">
                    {user.role === "administrator" && (
                      <button type="button" className="text-teal-800" onClick={() => { setCorrection(row); setReason(""); setNextStatus(row.status === "late" ? "present" : "excused"); }}>
                        Correct
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {rows && rows.items.length > 0 && (
        <ul className="space-y-3 md:hidden">
          {rows.items.map((row) => (
            <li key={row.id} className="rounded-2xl border border-[#e6dfd2] bg-white p-4 shadow-sm">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate font-medium text-slate-900">{row.student_name}</p>
                  <p className="text-xs text-slate-500" dir="ltr">{row.student_number}</p>
                </div>
                <StatusPill tone={row.source}>{row.source}</StatusPill>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-slate-600">
                <dt>RFID time</dt><dd className="text-right text-slate-900">{row.rfid_scanned_at_local || row.attendance_time_local}</dd>
                <dt>Room</dt><dd className="text-right text-slate-900" dir="ltr">{row.classroom_name}</dd>
                <dt>Status</dt><dd className="text-right text-slate-900">{row.status}</dd>
                <dt>Method</dt><dd className="text-right text-slate-900">{row.verification_method}</dd>
              </dl>
              {user.role === "administrator" && (
                <button type="button" className="mt-3 text-sm font-medium text-teal-800" onClick={() => { setCorrection(row); setReason(""); setNextStatus(row.status === "late" ? "present" : "excused"); }}>
                  Correct
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {rows && <Pager page={rows.page} pages={rows.pages} total={rows.total} label="records" onPage={(next) => load(filters, next).catch((err) => setError(err.message))} />}
      {correction && (
        <Modal title="Correct attendance" onClose={() => setCorrection(null)}>
          <form
            className="space-y-3"
            onSubmit={async (event) => {
              event.preventDefault();
              setError("");
              try {
                await api(`/api/v1/attendance/${correction.id}/correction`, {
                  method: "PATCH",
                  body: { status: nextStatus, reason },
                });
                setNotice("Correction saved. The original RFID scan time was kept.");
                setCorrection(null);
                await load();
              } catch (err) {
                setError(err.message);
              }
            }}
          >
            <p className="text-sm text-slate-600">
              {correction.student_name} · scan {correction.rfid_scanned_at_local || correction.attendance_time_local}. This does not delete the row or change the scan time.
            </p>
            <Field label="New status">
              <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={nextStatus} onChange={(event) => setNextStatus(event.target.value)}>
                <option value="present">Present</option>
                <option value="late">Late</option>
                <option value="absent">Absent</option>
                <option value="excused">Excused</option>
              </select>
            </Field>
            <Field label="Reason">
              <TextInput value={reason} onChange={(event) => setReason(event.target.value)} required minLength={8} />
            </Field>
            <Button type="submit">Save correction</Button>
          </form>
        </Modal>
      )}
    </div>
  );
}

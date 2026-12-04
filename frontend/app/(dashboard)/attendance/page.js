"use client";

import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { RESULT_HELP, badgeClass } from "../../../lib/results";
import { Banner, Button, Empty, Field, TextInput } from "../../../components/ui";

export default function AttendancePage() {
  const [filters, setFilters] = useState({ on_date: "", student_id: "", classroom_id: "", device_id: "", method: "" });
  const [rows, setRows] = useState(null);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");

  async function load(next = filters) {
    const params = new URLSearchParams();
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
    Promise.all([api("/api/v1/attendance"), api("/api/v1/attendance/summary/today")])
      .then(([page, today]) => {
        setRows(page);
        setSummary(today);
        setFilters((current) => (current.on_date ? current : { ...current, on_date: today.date }));
      })
      .catch((err) => setError(err.message));
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Attendance</h1>
        <p className="text-sm text-slate-500">Times are shown in the school timezone. Failures are not attendance rows.</p>
      </div>
      <Banner>{error}</Banner>
      {summary && (
        <p className="text-sm text-slate-600">
          {summary.date}: {summary.verified_count} face-verified, {summary.manual_count} manual, {summary.failed_attempts} failed attempts.
        </p>
      )}
      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-5"
        onSubmit={(event) => {
          event.preventDefault();
          load().catch((err) => setError(err.message));
        }}
      >
        <Field label="Date"><TextInput type="date" value={filters.on_date} onChange={(event) => setFilters({ ...filters, on_date: event.target.value })} /></Field>
        <Field label="Student id"><TextInput value={filters.student_id} onChange={(event) => setFilters({ ...filters, student_id: event.target.value })} /></Field>
        <Field label="Classroom id"><TextInput value={filters.classroom_id} onChange={(event) => setFilters({ ...filters, classroom_id: event.target.value })} /></Field>
        <Field label="Device id"><TextInput value={filters.device_id} onChange={(event) => setFilters({ ...filters, device_id: event.target.value })} /></Field>
        <Field label="Method">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={filters.method} onChange={(event) => setFilters({ ...filters, method: event.target.value })}>
            <option value="">Any</option>
            <option value="rfid_face">RFID + face</option>
            <option value="manual_override">Manual override</option>
          </select>
        </Field>
        <div className="md:col-span-5"><Button type="submit" tone="quiet">Apply filters</Button></div>
      </form>
      <div className="grid gap-2 md:grid-cols-2">
        {Object.entries(RESULT_HELP).slice(0, 4).map(([code, text]) => (
          <p key={code} className="text-xs text-slate-500"><span className={`mr-2 rounded-full px-2 py-0.5 ${badgeClass(code)}`}>{code}</span>{text}</p>
        ))}
      </div>
      {rows && rows.items.length === 0 && <Empty>No attendance records for this filter.</Empty>}
      {rows && rows.items.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr><th className="px-3 py-2">When</th><th className="px-3 py-2">Student</th><th className="px-3 py-2">Classroom</th><th className="px-3 py-2">Device</th><th className="px-3 py-2">Method</th><th className="px-3 py-2">Score</th></tr>
            </thead>
            <tbody>
              {rows.items.map((row) => (
                <tr key={row.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">{row.attendance_time_local}</td>
                  <td className="px-3 py-2">{row.student_number} · {row.student_name}</td>
                  <td className="px-3 py-2">{row.classroom_code}</td>
                  <td className="px-3 py-2">{row.device_id || "—"}</td>
                  <td className="px-3 py-2">{row.verification_method}</td>
                  <td className="px-3 py-2">{row.face_similarity == null ? "—" : Number(row.face_similarity).toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

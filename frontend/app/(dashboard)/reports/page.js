"use client";

import { useEffect, useState } from "react";
import { api, downloadCsv } from "../../../lib/api";
import { Banner, Button, CodeName, Empty, Field, ShortCode, TextInput } from "../../../components/ui";

export default function ReportsPage() {
  const [date, setDate] = useState("");
  const [daily, setDaily] = useState(null);
  const [studentId, setStudentId] = useState("");
  const [history, setHistory] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    api("/api/v1/attendance/summary/today")
      .then((summary) => {
        setDate(summary.date);
        return api(`/api/v1/attendance/reports/daily?on_date=${summary.date}`);
      })
      .then(setDaily)
      .catch((err) => setError(err.message));
  }, []);

  async function runDaily(event) {
    event.preventDefault();
    setError("");
    try {
      setDaily(await api(`/api/v1/attendance/reports/daily?on_date=${date}`));
    } catch (err) {
      setError(err.message);
    }
  }

  async function runStudent(event) {
    event.preventDefault();
    setError("");
    try {
      setHistory(await api(`/api/v1/attendance/reports/students/${studentId}`));
    } catch (err) {
      setError(err.message);
    }
  }

  async function exportCsv() {
    setError("");
    try {
      await downloadCsv(`/api/v1/attendance/export?on_date=${date}`, `attendance-${date}.csv`);
      setNotice("CSV downloaded.");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Reports</h1>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      <form onSubmit={runDaily} className="flex flex-wrap items-end gap-3">
        <Field label="Campus date"><TextInput type="date" value={date} onChange={(event) => setDate(event.target.value)} required /></Field>
        <Button type="submit" tone="quiet">Daily report</Button>
        <Button type="button" onClick={exportCsv}>Export CSV</Button>
      </form>
      {daily && daily.classrooms.length === 0 && <Empty>No classrooms to report.</Empty>}
      {daily && daily.classrooms.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500"><tr><th className="px-3 py-2">Classroom</th><th className="px-3 py-2">Verified</th><th className="px-3 py-2">Manual</th></tr></thead>
            <tbody>
              {daily.classrooms.map((room) => (
                <tr key={room.classroom_id} className="border-t border-slate-100">
                  <td className="px-3 py-2" dir="ltr"><CodeName code={room.code} name={room.name} /></td>
                  <td className="px-3 py-2">{room.verified}</td>
                  <td className="px-3 py-2">{room.manual}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <form onSubmit={runStudent} className="flex flex-wrap items-end gap-3">
        <Field label="Student id"><TextInput value={studentId} onChange={(event) => setStudentId(event.target.value)} required /></Field>
        <Button type="submit" tone="quiet">Student history</Button>
      </form>
      {history && (
        <div className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <p className="mb-2 font-medium">{history.student.student_number} · {history.student.name}</p>
          {history.items.length === 0 && <Empty>No attendance history.</Empty>}
          <ul className="space-y-1">
            {history.items.map((item) => (
              <li key={item.id} dir="ltr">{item.attendance_date} {item.attendance_time_local} · <ShortCode value={item.classroom_code} /> · {item.verification_method}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

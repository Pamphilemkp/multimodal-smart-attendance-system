"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { useSession } from "../../../components/Session";
import { Banner, Button, Empty, Field, Modal, TextInput } from "../../../components/ui";

const EMPTY = { student_number: "", first_name: "", last_name: "", class_name: "", email: "" };

export default function StudentsPage() {
  const user = useSession();
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const admin = user.role === "administrator";

  async function load(q = query) {
    setError("");
    try {
      const data = await api(`/api/v1/students?q=${encodeURIComponent(q)}&page_size=50`);
      setRows(data);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    api("/api/v1/students?q=&page_size=50")
      .then(setRows)
      .catch((err) => setError(err.message));
  }, []);

  async function create(event) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/v1/students", { method: "POST", body: form });
      setOpen(false);
      setForm(EMPTY);
      setNotice("Student created.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function deactivate(id) {
    if (!window.confirm("Deactivate this student? Past attendance stays. RFID scans will not match until the student is active again.")) return;
    try {
      await api(`/api/v1/students/${id}`, { method: "DELETE" });
      setNotice("Student deactivated.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Students</h1>
          <p className="text-sm text-slate-500">Search by name, number, or academic group.</p>
        </div>
        {admin && <Button onClick={() => setOpen(true)}>Add student</Button>}
      </div>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          load();
        }}
      >
        <TextInput placeholder="Search" value={query} onChange={(event) => setQuery(event.target.value)} />
        <Button type="submit" tone="quiet">Search</Button>
      </form>
      {rows && rows.items.length === 0 && <Empty>No students match this view.</Empty>}
      {rows && rows.items.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr>
                <th className="px-3 py-2">Number</th>
                <th className="px-3 py-2">Name</th>
                <th className="px-3 py-2">Group</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {rows.items.map((student) => (
                <tr key={student.id} className="border-t border-slate-100">
                  <td className="px-3 py-2" dir="ltr">{student.student_number}</td>
                  <td className="px-3 py-2" dir="ltr">
                    <Link className="text-teal-800" href={`/students/${student.id}`}>{student.first_name} {student.last_name}</Link>
                  </td>
                  <td className="px-3 py-2" dir="ltr">{student.class_name}</td>
                  <td className="px-3 py-2">{student.is_active ? "Active" : "Inactive"}</td>
                  <td className="px-3 py-2 text-right">
                    {admin && student.is_active && (
                      <button type="button" className="text-rose-700" onClick={() => deactivate(student.id)}>Deactivate</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {open && (
        <Modal title="Add student" onClose={() => setOpen(false)}>
          <form className="space-y-3" onSubmit={create}>
            {["student_number", "first_name", "last_name", "class_name", "email"].map((key) => (
              <Field key={key} label={key.replace("_", " ")}>
                <TextInput value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })} required={key !== "email"} />
              </Field>
            ))}
            <Button type="submit">Save</Button>
          </form>
        </Modal>
      )}
    </div>
  );
}

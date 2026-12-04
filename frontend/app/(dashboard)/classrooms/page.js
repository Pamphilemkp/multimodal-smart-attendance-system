"use client";

import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { useSession } from "../../../components/Session";
import { Banner, Button, Empty, Field, TextInput } from "../../../components/ui";

export default function ClassroomsPage() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState({ name: "", code: "", location: "" });

  async function load() {
    setRows(await api("/api/v1/classrooms?page_size=100"));
  }

  useEffect(() => {
    api("/api/v1/classrooms?page_size=100")
      .then(setRows)
      .catch((err) => setError(err.message));
  }, []);

  async function create(event) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/v1/classrooms", { method: "POST", body: form });
      setForm({ name: "", code: "", location: "" });
      setNotice("Classroom saved.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function deactivate(id) {
    try {
      await api(`/api/v1/classrooms/${id}`, { method: "DELETE" });
      setNotice("Classroom deactivated.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Classrooms</h1>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      {admin && (
        <form onSubmit={create} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-4">
          <Field label="Name"><TextInput value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required /></Field>
          <Field label="Code"><TextInput value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} required /></Field>
          <Field label="Location"><TextInput value={form.location} onChange={(event) => setForm({ ...form, location: event.target.value })} /></Field>
          <div className="flex items-end"><Button type="submit">Add</Button></div>
        </form>
      )}
      {rows && rows.items.length === 0 && <Empty>No classrooms yet.</Empty>}
      {rows && rows.items.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500"><tr><th className="px-3 py-2">Code</th><th className="px-3 py-2">Name</th><th className="px-3 py-2">Location</th><th className="px-3 py-2">Status</th><th /></tr></thead>
            <tbody>
              {rows.items.map((room) => (
                <tr key={room.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">{room.code}</td>
                  <td className="px-3 py-2">{room.name}</td>
                  <td className="px-3 py-2">{room.location || "—"}</td>
                  <td className="px-3 py-2">{room.is_active ? "Active" : "Inactive"}</td>
                  <td className="px-3 py-2 text-right">{admin && room.is_active && <button type="button" className="text-rose-700" onClick={() => deactivate(room.id)}>Deactivate</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

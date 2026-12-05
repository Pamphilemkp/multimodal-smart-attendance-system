"use client";

import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { useSession } from "../../../components/Session";
import { Banner, Button, Empty, Field, ShortCode, TextInput } from "../../../components/ui";
import { codeNameLabel } from "../../../lib/codes.mjs";

export default function ClassroomsPage() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [buildings, setBuildings] = useState([]);
  const [buildingForm, setBuildingForm] = useState({ name: "", code: "" });
  const [form, setForm] = useState({ name: "", code: "", location: "", building_id: "" });

  async function load() {
    const [rooms, buildingRows] = await Promise.all([
      api("/api/v1/classrooms?page_size=100"),
      api("/api/v1/buildings"),
    ]);
    setRows(rooms);
    setBuildings(buildingRows);
  }

  useEffect(() => {
    Promise.all([api("/api/v1/classrooms?page_size=100"), api("/api/v1/buildings")])
      .then(([rooms, buildingRows]) => {
        setRows(rooms);
        setBuildings(buildingRows);
      })
      .catch((err) => setError(err.message));
  }, []);

  async function create(event) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/v1/classrooms", {
        method: "POST",
        body: {
          name: form.name,
          code: form.code,
          location: form.location,
          building_id: form.building_id ? Number(form.building_id) : null,
        },
      });
      setForm({ name: "", code: "", location: "", building_id: "" });
      setNotice("Classroom saved.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function createBuilding(event) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/v1/buildings", { method: "POST", body: buildingForm });
      setBuildingForm({ name: "", code: "" });
      setNotice("Building saved. Example names only; this is not a real CIU building.");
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
        <form onSubmit={createBuilding} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3">
          <h2 className="md:col-span-3 font-semibold">Campus building</h2>
          <Field label="Name"><TextInput value={buildingForm.name} onChange={(event) => setBuildingForm({ ...buildingForm, name: event.target.value })} required /></Field>
          <Field label="Code"><TextInput dir="ltr" value={buildingForm.code} onChange={(event) => setBuildingForm({ ...buildingForm, code: event.target.value })} required /></Field>
          <div className="flex items-end"><Button type="submit">Add building</Button></div>
        </form>
      )}
      {admin && (
        <form onSubmit={create} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-4">
          <h2 className="md:col-span-4 font-semibold">Room</h2>
          <Field label="Name"><TextInput value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required /></Field>
          <Field label="Code"><TextInput dir="ltr" value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} required /></Field>
          <Field label="Building">
            <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={form.building_id} onChange={(event) => setForm({ ...form, building_id: event.target.value })}>
              <option value="">No building</option>
              {buildings.filter((item) => item.is_active).map((item) => (
                <option key={item.id} dir="ltr" value={item.id}>{codeNameLabel(item.code, item.name)}</option>
              ))}
            </select>
          </Field>
          <Field label="Location"><TextInput value={form.location} onChange={(event) => setForm({ ...form, location: event.target.value })} /></Field>
          <div className="flex items-end"><Button type="submit">Add room</Button></div>
        </form>
      )}
      {rows && rows.items.length === 0 && <Empty>No classrooms yet.</Empty>}
      {rows && rows.items.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500"><tr><th className="px-3 py-2">Code</th><th className="px-3 py-2">Name</th><th className="px-3 py-2">Building</th><th className="px-3 py-2">Location</th><th className="px-3 py-2">Status</th><th /></tr></thead>
            <tbody>
              {rows.items.map((room) => (
                <tr key={room.id} className="border-t border-slate-100">
                  <td className="px-3 py-2"><ShortCode value={room.code} /></td>
                  <td className="px-3 py-2" dir="ltr">{room.name}</td>
                  <td className="px-3 py-2" dir="ltr">{buildings.find((item) => item.id === room.building_id)?.name || "—"}</td>
                  <td className="px-3 py-2" dir="ltr">{room.location || "—"}</td>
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

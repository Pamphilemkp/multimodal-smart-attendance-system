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
  const [form, setForm] = useState({ id: null, name: "", code: "", location: "", building_id: "" });
  const [buildingEdit, setBuildingEdit] = useState(null);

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
      if (form.id) {
        await api(`/api/v1/classrooms/${form.id}`, {
          method: "PATCH",
          body: {
            name: form.name,
            code: form.code,
            location: form.location,
            building_id: form.building_id ? Number(form.building_id) : null,
          },
        });
        setNotice("Classroom updated.");
      } else {
        await api("/api/v1/classrooms", {
          method: "POST",
          body: {
            name: form.name,
            code: form.code,
            location: form.location,
            building_id: form.building_id ? Number(form.building_id) : null,
          },
        });
        setNotice("Classroom saved.");
      }
      setForm({ id: null, name: "", code: "", location: "", building_id: "" });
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
      <div>
        <h1 className="text-2xl font-semibold">Classrooms</h1>
        <p className="text-sm text-slate-500">A classroom is a physical room. Building names on this desk are examples, not official CIU rooms.</p>
      </div>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      {rows === null && !error && <p className="text-sm text-slate-500">Loading rooms…</p>}
      {admin && (
        <form
          onSubmit={async (event) => {
            event.preventDefault();
            setError("");
            try {
              if (buildingEdit) {
                await api(`/api/v1/buildings/${buildingEdit}`, { method: "PATCH", body: buildingForm });
                setNotice("Building updated. Example names only; this is not a real CIU building.");
              } else {
                await api("/api/v1/buildings", { method: "POST", body: buildingForm });
                setNotice("Building saved. Example names only; this is not a real CIU building.");
              }
              setBuildingForm({ name: "", code: "" });
              setBuildingEdit(null);
              await load();
            } catch (err) {
              setError(err.message);
            }
          }}
          className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3"
        >
          <h2 className="md:col-span-3 font-semibold">{buildingEdit ? "Edit building" : "Campus building"}</h2>
          <Field label="Name"><TextInput value={buildingForm.name} onChange={(event) => setBuildingForm({ ...buildingForm, name: event.target.value })} required /></Field>
          <Field label="Code"><TextInput dir="ltr" value={buildingForm.code} onChange={(event) => setBuildingForm({ ...buildingForm, code: event.target.value })} required /></Field>
          <div className="flex items-end gap-2">
            <Button type="submit">{buildingEdit ? "Save building" : "Add building"}</Button>
            {buildingEdit && <Button type="button" tone="quiet" onClick={() => { setBuildingEdit(null); setBuildingForm({ name: "", code: "" }); }}>Cancel</Button>}
          </div>
        </form>
      )}
      {buildings.length > 0 && (
        <ul className="space-y-1 rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          {buildings.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 py-1 last:border-0">
              <span dir="ltr">{codeNameLabel(item.code, item.name)}{item.is_active ? "" : " · inactive"}</span>
              {admin && (
                <span className="space-x-3">
                  <button type="button" className="text-teal-800" onClick={() => { setBuildingEdit(item.id); setBuildingForm({ name: item.name, code: item.code }); }}>Edit</button>
                  {item.is_active && (
                    <button
                      type="button"
                      className="text-rose-700"
                      onClick={async () => {
                        try {
                          await api(`/api/v1/buildings/${item.id}`, { method: "DELETE" });
                          setNotice("Building deactivated. Rooms stay, and attendance history stays.");
                          await load();
                        } catch (err) {
                          setError(err.message);
                        }
                      }}
                    >
                      Deactivate
                    </button>
                  )}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {admin && (
        <form onSubmit={create} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-4">
          <h2 className="md:col-span-4 font-semibold">{form.id ? "Edit room" : "Room"}</h2>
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
          <div className="flex items-end gap-2">
            <Button type="submit">{form.id ? "Save room" : "Add room"}</Button>
            {form.id && <Button type="button" tone="quiet" onClick={() => setForm({ id: null, name: "", code: "", location: "", building_id: "" })}>Cancel</Button>}
          </div>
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
                  <td className="px-3 py-2 text-right space-x-3">
                    {admin && <button type="button" className="text-teal-800" onClick={() => setForm({ id: room.id, name: room.name, code: room.code, location: room.location || "", building_id: room.building_id ? String(room.building_id) : "" })}>Edit</button>}
                    {admin && room.is_active && <button type="button" className="text-rose-700" onClick={() => deactivate(room.id)}>Deactivate</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

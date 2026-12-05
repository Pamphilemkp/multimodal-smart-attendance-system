"use client";

import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { useSession } from "../../../components/Session";
import { Banner, Button, Empty, Field, LtrText, Modal, TextInput } from "../../../components/ui";

const EMPTY = { device_id: "", name: "", classroom_id: "", device_type: "esp32_node", camera_capture_url: "" };

export default function DevicesPage() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [rows, setRows] = useState(null);
  const [rooms, setRooms] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState(EMPTY);
  const [secret, setSecret] = useState("");
  const [events, setEvents] = useState(null);
  const [editing, setEditing] = useState(null);

  async function load() {
    const [devices, classrooms] = await Promise.all([
      api("/api/v1/devices?page_size=100"),
      api("/api/v1/classrooms?page_size=100&is_active=true"),
    ]);
    setRows(devices);
    setRooms(classrooms.items);
  }

  useEffect(() => {
    Promise.all([
      api("/api/v1/devices?page_size=100"),
      api("/api/v1/classrooms?page_size=100&is_active=true"),
    ])
      .then(([devices, classrooms]) => {
        setRows(devices);
        setRooms(classrooms.items);
      })
      .catch((err) => setError(err.message));
  }, []);

  async function create(event) {
    event.preventDefault();
    setError("");
    try {
      const created = await api("/api/v1/devices", {
        method: "POST",
        body: {
          ...form,
          classroom_id: form.classroom_id ? Number(form.classroom_id) : null,
          camera_capture_url: form.camera_capture_url || null,
        },
      });
      setSecret(created.api_key);
      setForm(EMPTY);
      setNotice("Device created. Copy the API key now. It is not shown again.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function deactivate(id) {
    if (!window.confirm("Deactivate this device? It can no longer authenticate. The record stays.")) return;
    try {
      await api(`/api/v1/devices/${id}/deactivate`, { method: "POST" });
      setNotice("Device deactivated. It can no longer authenticate.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function remove(device) {
    if (!window.confirm(`Delete ${device.name}? This removes the device when no scan or attendance still uses it. The stored API key is not shown.`)) return;
    try {
      await api(`/api/v1/devices/${device.id}`, { method: "DELETE" });
      setNotice("Device deleted.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Devices</h1>
        <p className="text-sm text-slate-500">Online means a recent authenticated call. An active database row by itself is not online.</p>
      </div>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      {admin && (
        <form onSubmit={create} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2">
          <Field label="Device id"><TextInput dir="ltr" value={form.device_id} onChange={(event) => setForm({ ...form, device_id: event.target.value })} required /></Field>
          <Field label="Name"><TextInput value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required /></Field>
          <Field label="Classroom">
            <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={form.classroom_id} onChange={(event) => setForm({ ...form, classroom_id: event.target.value })}>
              <option value="">Unassigned</option>
              {rooms.map((room) => <option key={room.id} dir="ltr" value={room.id}>{room.name}</option>)}
            </select>
          </Field>
          <Field label="Camera capture URL">
            <TextInput value={form.camera_capture_url} onChange={(event) => setForm({ ...form, camera_capture_url: event.target.value })} placeholder="Leave empty until the firmware URL is confirmed" />
          </Field>
          <div><Button type="submit">Create device</Button></div>
        </form>
      )}
      {rows && rows.items.length === 0 && <Empty>No device nodes yet.</Empty>}
      {rows && rows.items.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr><th className="px-3 py-2">Device</th><th className="px-3 py-2">Classroom</th><th className="px-3 py-2">Camera</th><th className="px-3 py-2">Last seen</th><th className="px-3 py-2">Link</th><th /></tr>
            </thead>
            <tbody>
              {rows.items.map((device) => (
                <tr key={device.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">{device.name}<div className="text-xs text-slate-500"><LtrText>{device.device_id}</LtrText></div></td>
                  <td className="px-3 py-2">{device.classroom_name || "—"}</td>
                  <td className="max-w-xs truncate px-3 py-2">{device.camera_capture_url || "Not set"}</td>
                  <td className="px-3 py-2">{device.last_seen_at ? device.last_seen_at.replace("T", " ").slice(0, 19) : "Never"}</td>
                  <td className="px-3 py-2">{device.online ? "Online" : "Not recently seen"}{device.is_active ? "" : " · inactive"}</td>
                  <td className="px-3 py-2 text-right space-x-3">
                    <button type="button" className="text-teal-800" onClick={() => api(`/api/v1/devices/${device.id}/events`).then(setEvents).catch((err) => setError(err.message))}>Activity</button>
                    {admin && <button type="button" className="text-teal-800" onClick={() => setEditing({ id: device.id, name: device.name, classroom_id: device.classroom_id ? String(device.classroom_id) : "", camera_capture_url: device.camera_capture_url || "", is_active: device.is_active })}>Edit</button>}
                    {admin && device.is_active && <button type="button" className="text-slate-600" onClick={() => deactivate(device.id)}>Deactivate</button>}
                    {admin && <button type="button" className="text-rose-700" onClick={() => remove(device)}>Delete</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {events && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="font-semibold">Recent device activity</h2>
            <button type="button" className="text-slate-500" onClick={() => setEvents(null)}>Close</button>
          </div>
          {events.length === 0 && <p className="text-slate-500">No scans recorded for this device.</p>}
          <ul className="space-y-1">
            {events.map((item) => (
              <li key={item.id}>{item.created_at?.replace("T", " ").slice(0, 19)} · {item.event_type} · {item.result_code || item.processing_status}</li>
            ))}
          </ul>
        </section>
      )}
      {editing && (
        <form
          className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2"
          onSubmit={async (event) => {
            event.preventDefault();
            setError("");
            try {
              await api(`/api/v1/devices/${editing.id}`, {
                method: "PATCH",
                body: {
                  name: editing.name,
                  classroom_id: editing.classroom_id ? Number(editing.classroom_id) : null,
                  clear_classroom: !editing.classroom_id,
                  camera_capture_url: editing.camera_capture_url || null,
                  is_active: editing.is_active,
                },
              });
              setEditing(null);
              setNotice("Device updated.");
              await load();
            } catch (err) {
              setError(err.message);
            }
          }}
        >
          <h2 className="md:col-span-2 font-semibold">Edit device</h2>
          <Field label="Name"><TextInput value={editing.name} onChange={(event) => setEditing({ ...editing, name: event.target.value })} required /></Field>
          <Field label="Classroom">
            <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={editing.classroom_id} onChange={(event) => setEditing({ ...editing, classroom_id: event.target.value })}>
              <option value="">Unassigned</option>
              {rooms.map((room) => <option key={room.id} value={room.id}>{room.name}</option>)}
            </select>
          </Field>
          <Field label="Camera capture URL">
            <TextInput value={editing.camera_capture_url} onChange={(event) => setEditing({ ...editing, camera_capture_url: event.target.value })} />
          </Field>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={editing.is_active} onChange={(event) => setEditing({ ...editing, is_active: event.target.checked })} />
            Active
          </label>
          <div className="flex gap-2">
            <Button type="submit">Save device</Button>
            <Button type="button" tone="quiet" onClick={() => setEditing(null)}>Cancel</Button>
          </div>
        </form>
      )}
      {secret && (
        <Modal title="Device API key" onClose={() => setSecret("")}>
          <p className="mb-2 text-sm text-slate-600">Shown once. Store it on the device. The database keeps only a hash.</p>
          <pre className="overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-teal-100">{secret}</pre>
        </Modal>
      )}
    </div>
  );
}

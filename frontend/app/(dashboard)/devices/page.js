"use client";

import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { useSession } from "../../../components/Session";
import { Banner, Button, Empty, Field, LtrText, Modal, TextInput } from "../../../components/ui";

const EMPTY = { device_id: "", name: "", school_class_id: "", device_type: "esp32_node", camera_capture_url: "" };

function classOptionLabel(item) {
  const place = item.room_name ? item.room_name : "no room yet";
  return `${item.code} · ${item.name} · ${place}`;
}

export default function DevicesPage() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [rows, setRows] = useState(null);
  const [classes, setClasses] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState(EMPTY);
  const [secret, setSecret] = useState("");
  const [events, setEvents] = useState(null);
  const [editing, setEditing] = useState(null);

  function classForId(classId) {
    return classes.find((item) => String(item.id) === String(classId)) || null;
  }

  function roomIdForClass(classId) {
    const item = classForId(classId);
    if (!classId) return null;
    if (!item?.classroom_id) return undefined;
    return item.classroom_id;
  }

  function classIdForDevice(device) {
    const match = classes.find((item) => item.classroom_id && item.classroom_id === device.classroom_id);
    return match ? String(match.id) : "";
  }

  function placeLabel(device) {
    const match = classes.find((item) => item.classroom_id && item.classroom_id === device.classroom_id);
    if (match) return `${match.code} · ${match.room_name || "room"}`;
    return device.classroom_name || "—";
  }

  async function load() {
    const [devices, classPage] = await Promise.all([
      api("/api/v1/devices?page_size=100"),
      api("/api/v1/school-classes?page_size=200&is_active=true"),
    ]);
    setRows(devices);
    setClasses(classPage.items);
  }

  useEffect(() => {
    Promise.all([
      api("/api/v1/devices?page_size=100"),
      api("/api/v1/school-classes?page_size=200&is_active=true"),
    ])
      .then(([devices, classPage]) => {
        setRows(devices);
        setClasses(classPage.items);
      })
      .catch((err) => setError(err.message));
  }, []);

  async function create(event) {
    event.preventDefault();
    setError("");
    const roomId = roomIdForClass(form.school_class_id);
    if (roomId === undefined) {
      setError("Add a room name on this class before assigning a device.");
      return;
    }
    try {
      const created = await api("/api/v1/devices", {
        method: "POST",
        body: {
          device_id: form.device_id,
          name: form.name,
          device_type: form.device_type,
          classroom_id: roomId,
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
        <p className="text-sm text-slate-500">A device sits in a class&apos;s room. Choose the class. If that class has no room yet, type the room name on the class in Academics. Online means a recent authenticated call.</p>
      </div>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      {admin && (
        <form onSubmit={create} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2">
          <Field label="Device id"><TextInput dir="ltr" value={form.device_id} onChange={(event) => setForm({ ...form, device_id: event.target.value })} required /></Field>
          <Field label="Name"><TextInput value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required /></Field>
          <Field label="Class">
            <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={form.school_class_id} onChange={(event) => setForm({ ...form, school_class_id: event.target.value })}>
              <option value="">Unassigned</option>
              {classes.map((item) => <option key={item.id} dir="ltr" value={item.id}>{classOptionLabel(item)}</option>)}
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
              <tr><th className="px-3 py-2">Device</th><th className="px-3 py-2">Class</th><th className="px-3 py-2">Camera</th><th className="px-3 py-2">Last seen</th><th className="px-3 py-2">Link</th><th /></tr>
            </thead>
            <tbody>
              {rows.items.map((device) => (
                <tr key={device.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">{device.name}<div className="text-xs text-slate-500"><LtrText>{device.device_id}</LtrText></div></td>
                  <td className="px-3 py-2" dir="ltr">{placeLabel(device)}</td>
                  <td className="max-w-xs truncate px-3 py-2">{device.camera_capture_url || "Not set"}</td>
                  <td className="px-3 py-2">{device.last_seen_at ? device.last_seen_at.replace("T", " ").slice(0, 19) : "Never"}</td>
                  <td className="px-3 py-2">{device.online ? "Online" : "Not recently seen"}{device.is_active ? "" : " · inactive"}</td>
                  <td className="px-3 py-2 text-right space-x-3">
                    <button type="button" className="text-teal-800" onClick={() => api(`/api/v1/devices/${device.id}/events`).then(setEvents).catch((err) => setError(err.message))}>Activity</button>
                    {admin && <button type="button" className="text-teal-800" onClick={() => setEditing({ id: device.id, name: device.name, school_class_id: classIdForDevice(device), camera_capture_url: device.camera_capture_url || "", is_active: device.is_active })}>Edit</button>}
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
            const roomId = roomIdForClass(editing.school_class_id);
            if (roomId === undefined) {
              setError("Add a room name on this class before assigning a device.");
              return;
            }
            try {
              await api(`/api/v1/devices/${editing.id}`, {
                method: "PATCH",
                body: {
                  name: editing.name,
                  classroom_id: roomId,
                  clear_classroom: roomId == null,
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
          <Field label="Class">
            <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={editing.school_class_id} onChange={(event) => setEditing({ ...editing, school_class_id: event.target.value })}>
              <option value="">Unassigned</option>
              {classes.map((item) => <option key={item.id} value={item.id}>{classOptionLabel(item)}</option>)}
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

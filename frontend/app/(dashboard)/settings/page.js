"use client";

import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { useSession } from "../../../components/Session";
import { Banner, Button, Empty, Field, SelectInput, TextInput } from "../../../components/ui";

export default function SettingsPage() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [settings, setSettings] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [account, setAccount] = useState({ full_name: "", email: "", password: "", role: "teacher" });
  const [staff, setStaff] = useState(null);
  const [editing, setEditing] = useState(null);

  async function loadStaff() {
    if (!admin) return;
    const page = await api("/api/v1/users?page_size=100");
    setStaff(page.items);
  }

  useEffect(() => {
    api("/api/v1/settings").then(setSettings).catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!admin) return undefined;
    api("/api/v1/users?page_size=100")
      .then((page) => setStaff(page.items))
      .catch((err) => setError(err.message));
    return undefined;
  }, [admin]);

  async function save(event) {
    event.preventDefault();
    setError("");
    try {
      const saved = await api("/api/v1/settings", {
        method: "PUT",
        body: {
          school_timezone: settings.school_timezone,
          verification_session_seconds: Number(settings.verification_session_seconds),
          camera_capture_delay_ms: Number(settings.camera_capture_delay_ms),
          camera_timeout_seconds: Number(settings.camera_timeout_seconds),
          sface_cosine_threshold: Number(settings.sface_cosine_threshold),
          min_face_size_px: Number(settings.min_face_size_px),
          device_online_seconds: Number(settings.device_online_seconds),
        },
      });
      setSettings(saved);
      setNotice("Settings saved.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function reloadModels() {
    setError("");
    try {
      await api("/api/v1/settings/recognition/reload", { method: "POST" });
      setSettings(await api("/api/v1/settings"));
      setNotice("Recognition status reloaded.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function createUser(event) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/v1/users", { method: "POST", body: account });
      setAccount({ full_name: "", email: "", password: "", role: "teacher" });
      setNotice("Staff account created.");
      await loadStaff();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!settings) return <p className="text-sm text-slate-500">Loading settings…</p>;
  const recognition = settings.recognition;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4">
        <h2 className="font-semibold">Recognition</h2>
        <p className="mt-1 text-sm text-slate-600">{recognition.message}</p>
        <p className="mt-2 text-sm text-slate-500">
          Adapter {recognition.adapter_name} · metric {recognition.metric} · threshold {recognition.threshold} · models {recognition.models_installed ? "installed" : "missing"} · {recognition.operational ? "operational" : "needs configuration"}
        </p>
        {admin && <div className="mt-3"><Button type="button" tone="quiet" onClick={reloadModels}>Reload model status</Button></div>}
      </section>
      <form onSubmit={save} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2">
        <Field label="Campus timezone"><TextInput value={settings.school_timezone} disabled={!admin} onChange={(event) => setSettings({ ...settings, school_timezone: event.target.value })} /></Field>
        <Field label="Verification window (seconds)"><TextInput type="number" value={settings.verification_session_seconds} disabled={!admin} onChange={(event) => setSettings({ ...settings, verification_session_seconds: event.target.value })} /></Field>
        <Field label="Camera delay (ms)"><TextInput type="number" value={settings.camera_capture_delay_ms} disabled={!admin} onChange={(event) => setSettings({ ...settings, camera_capture_delay_ms: event.target.value })} /></Field>
        <Field label="Camera timeout (seconds)"><TextInput type="number" step="0.1" value={settings.camera_timeout_seconds} disabled={!admin} onChange={(event) => setSettings({ ...settings, camera_timeout_seconds: event.target.value })} /></Field>
        <Field label="Cosine threshold"><TextInput type="number" step="0.001" value={settings.sface_cosine_threshold} disabled={!admin} onChange={(event) => setSettings({ ...settings, sface_cosine_threshold: event.target.value })} /></Field>
        <Field label="Minimum face size (px)"><TextInput type="number" value={settings.min_face_size_px} disabled={!admin} onChange={(event) => setSettings({ ...settings, min_face_size_px: event.target.value })} /></Field>
        <Field label="Online window (seconds)"><TextInput type="number" value={settings.device_online_seconds} disabled={!admin} onChange={(event) => setSettings({ ...settings, device_online_seconds: event.target.value })} /></Field>
        {admin && <div className="md:col-span-2"><Button type="submit">Save settings</Button></div>}
      </form>
      {admin && (
        <form onSubmit={createUser} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2">
          <h2 className="md:col-span-2 font-semibold">Staff account</h2>
          <Field label="Full name"><TextInput value={account.full_name} onChange={(event) => setAccount({ ...account, full_name: event.target.value })} required /></Field>
          <Field label="Email"><TextInput type="email" value={account.email} onChange={(event) => setAccount({ ...account, email: event.target.value })} required /></Field>
          <Field label="Password"><TextInput type="password" value={account.password} onChange={(event) => setAccount({ ...account, password: event.target.value })} required /></Field>
          <Field label="Role">
            <SelectInput value={account.role} onChange={(event) => setAccount({ ...account, role: event.target.value })}>
              <option value="teacher">Lecturer</option>
              <option value="administrator">Administrator</option>
            </SelectInput>
          </Field>
          <div><Button type="submit">Create account</Button></div>
        </form>
      )}
      {admin && editing && (
        <form
          className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2"
          onSubmit={async (event) => {
            event.preventDefault();
            setError("");
            try {
              await api(`/api/v1/users/${editing.id}`, {
                method: "PATCH",
                body: { full_name: editing.full_name, role: editing.role, is_active: editing.is_active },
              });
              setEditing(null);
              setNotice("Staff account updated.");
              await loadStaff();
            } catch (err) {
              setError(err.message);
            }
          }}
        >
          <h2 className="md:col-span-2 font-semibold">Edit staff account</h2>
          <Field label="Full name"><TextInput value={editing.full_name} onChange={(event) => setEditing({ ...editing, full_name: event.target.value })} required /></Field>
          <Field label="Role">
            <SelectInput value={editing.role} onChange={(event) => setEditing({ ...editing, role: event.target.value })}>
              <option value="teacher">Lecturer</option>
              <option value="administrator">Administrator</option>
            </SelectInput>
          </Field>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={editing.is_active} onChange={(event) => setEditing({ ...editing, is_active: event.target.checked })} />
            Active
          </label>
          <div className="flex gap-2">
            <Button type="submit">Save changes</Button>
            <Button type="button" tone="quiet" onClick={() => setEditing(null)}>Cancel</Button>
          </div>
        </form>
      )}
      {admin && staff && staff.length === 0 && <Empty>No staff accounts yet.</Empty>}
      {admin && staff && staff.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr><th className="px-3 py-2">Name</th><th className="px-3 py-2">Email</th><th className="px-3 py-2">Role</th><th className="px-3 py-2">Status</th><th /></tr>
            </thead>
            <tbody>
              {staff.map((person) => (
                <tr key={person.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">{person.full_name}</td>
                  <td className="px-3 py-2" dir="ltr">{person.email}</td>
                  <td className="px-3 py-2">{person.role === "teacher" ? "Lecturer" : "Administrator"}</td>
                  <td className="px-3 py-2">{person.is_active ? "Active" : "Inactive"}</td>
                  <td className="px-3 py-2 text-right space-x-3">
                    <button type="button" className="text-teal-800" onClick={() => setEditing({ ...person })}>Edit</button>
                    {person.is_active && person.id !== user.id && (
                      <button
                        type="button"
                        className="text-rose-700"
                        onClick={async () => {
                          if (!window.confirm(`Deactivate ${person.full_name}? They will not be able to sign in.`)) return;
                          setError("");
                          try {
                            await api(`/api/v1/users/${person.id}/deactivate`, { method: "POST" });
                            setNotice("Staff account deactivated.");
                            await loadStaff();
                          } catch (err) {
                            setError(err.message);
                          }
                        }}
                      >
                        Deactivate
                      </button>
                    )}
                    {person.id !== user.id && (
                      <button
                        type="button"
                        className="text-rose-700"
                        onClick={async () => {
                          if (!window.confirm(`Delete ${person.full_name}? This removes the account when no class, timetable, or attendance still names them.`)) return;
                          setError("");
                          try {
                            await api(`/api/v1/users/${person.id}`, { method: "DELETE" });
                            setNotice("Staff account deleted.");
                            await loadStaff();
                          } catch (err) {
                            setError(err.message);
                          }
                        }}
                      >
                        Delete
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {admin && staff === null && !error && <p className="text-sm text-slate-500">Loading staff accounts…</p>}
    </div>
  );
}

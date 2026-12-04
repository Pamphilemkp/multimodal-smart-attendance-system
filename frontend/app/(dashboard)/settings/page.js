"use client";

import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { useSession } from "../../../components/Session";
import { Banner, Button, Field, TextInput } from "../../../components/ui";

export default function SettingsPage() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [settings, setSettings] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [account, setAccount] = useState({ full_name: "", email: "", password: "", role: "teacher" });

  useEffect(() => {
    api("/api/v1/settings").then(setSettings).catch((err) => setError(err.message));
  }, []);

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
        <Field label="School timezone"><TextInput value={settings.school_timezone} disabled={!admin} onChange={(event) => setSettings({ ...settings, school_timezone: event.target.value })} /></Field>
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
            <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={account.role} onChange={(event) => setAccount({ ...account, role: event.target.value })}>
              <option value="teacher">Teacher</option>
              <option value="administrator">Administrator</option>
            </select>
          </Field>
          <div><Button type="submit">Create account</Button></div>
        </form>
      )}
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import { api } from "../../../../lib/api";
import { RESULT_HELP, badgeClass } from "../../../../lib/results";
import { Banner, Button, Field, TextInput } from "../../../../components/ui";

export default function SimulatePage() {
  const [enabled, setEnabled] = useState(null);
  const [devices, setDevices] = useState([]);
  const [form, setForm] = useState({ device_id: "", card_uid: "", event_id: "" });
  const [result, setResult] = useState(null);
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/v1/settings")
      .then(async (settings) => {
        setEnabled(settings.dev_rfid_simulation);
        if (settings.dev_rfid_simulation) {
          const page = await api("/api/v1/devices?page_size=100");
          setDevices(page.items);
          if (page.items[0]) setForm((current) => ({ ...current, device_id: page.items[0].device_id }));
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  async function scan(event) {
    event.preventDefault();
    setError("");
    try {
      const body = {
        device_id: form.device_id,
        card_uid: form.card_uid,
        event_id: form.event_id || `sim-${Date.now()}`,
      };
      const response = await api("/api/v1/dev/rfid/simulate", { method: "POST", body });
      setResult(response);
      setForm((current) => ({ ...current, event_id: "" }));
    } catch (err) {
      setError(err.message);
    }
  }

  async function upload(event) {
    event.preventDefault();
    if (!result?.session_id || !file) return;
    const body = new FormData();
    body.append("image", file);
    try {
      const response = await api(`/api/v1/verification/${result.session_id}/image`, { method: "POST", body });
      setResult(response);
    } catch (err) {
      setError(err.message);
    }
  }

  if (enabled === null) return <p className="text-sm text-slate-500">Checking development tools…</p>;
  if (!enabled) {
    return (
      <div className="space-y-2">
        <h1 className="text-2xl font-semibold">RFID simulation</h1>
        <Banner kind="info">Development RFID simulation is disabled. It is forced off when ENVIRONMENT is production.</Banner>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">RFID simulation</h1>
        <p className="text-sm text-slate-500">This calls the same scan service as a device. It does not skip lookup, face verification, expiry, or duplicate prevention. It does not accept a student id.</p>
      </div>
      <Banner>{error}</Banner>
      <form onSubmit={scan} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3">
        <Field label="Device">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={form.device_id} onChange={(event) => setForm({ ...form, device_id: event.target.value })} required>
            <option value="">Select</option>
            {devices.map((device) => <option key={device.id} value={device.device_id}>{device.device_id}</option>)}
          </select>
        </Field>
        <Field label="Card UID"><TextInput value={form.card_uid} onChange={(event) => setForm({ ...form, card_uid: event.target.value })} required /></Field>
        <Field label="Event id (optional)"><TextInput value={form.event_id} onChange={(event) => setForm({ ...form, event_id: event.target.value })} /></Field>
        <div><Button type="submit">Send scan</Button></div>
      </form>
      {result && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <span className={`rounded-full px-2 py-0.5 text-xs ${badgeClass(result.result_code)}`}>{result.result_code}</span>
          <p className="mt-2">{result.display_message}</p>
          <p className="mt-1 text-slate-600">{RESULT_HELP[result.result_code]}</p>
          <p className="mt-1 text-slate-500">Session {result.session_id || "none"} · attendance created: {String(result.attendance_created)}</p>
          {result.result_code === "VERIFICATION_PENDING" && (
            <form onSubmit={upload} className="mt-3 space-y-2">
              <Field label="Submit a test image to this session">
                <input type="file" accept="image/png,image/jpeg" onChange={(event) => setFile(event.target.files?.[0] || null)} />
              </Field>
              <Button type="submit">Verify image</Button>
            </form>
          )}
        </section>
      )}
    </div>
  );
}

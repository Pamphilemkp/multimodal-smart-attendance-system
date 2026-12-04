"use client";

import { useEffect, useState } from "react";
import WebcamCapture from "../../../../components/WebcamCapture";
import { Banner, Button, Field, TextInput } from "../../../../components/ui";
import { api } from "../../../../lib/api";
import { RESULT_HELP, badgeClass } from "../../../../lib/results";

const DISABLED =
  "Development RFID simulation is disabled. To enable it for local development, set DEV_RFID_SIMULATION=true in backend/.env and restart the API. Do not enable it when ENVIRONMENT=production; production ignores this flag.";

export default function SimulatePage() {
  const [enabled, setEnabled] = useState(null);
  const [devices, setDevices] = useState([]);
  const [cards, setCards] = useState([]);
  const [form, setForm] = useState({ device_id: "", card_uid: "", card_choice: "", event_id: "" });
  const [result, setResult] = useState(null);
  const [student, setStudent] = useState(null);
  const [error, setError] = useState("");
  const [cameraOpen, setCameraOpen] = useState(false);

  useEffect(() => {
    api("/api/v1/settings")
      .then(async (settings) => {
        setEnabled(Boolean(settings.dev_rfid_simulation) && settings.environment !== "production");
        if (settings.dev_rfid_simulation && settings.environment !== "production") {
          const [devicePage, cardPage] = await Promise.all([
            api("/api/v1/devices?page_size=100&is_active=true"),
            api("/api/v1/rfid-cards?page_size=100&is_active=true"),
          ]);
          setDevices(devicePage.items);
          setCards(cardPage.items);
          if (devicePage.items[0]) setForm((current) => ({ ...current, device_id: devicePage.items[0].device_id }));
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => () => setCameraOpen(false), []);

  async function scan(event) {
    event.preventDefault();
    setError("");
    setStudent(null);
    setCameraOpen(false);
    const cardUid = form.card_choice || form.card_uid;
    try {
      const response = await api("/api/v1/dev/rfid/simulate", {
        method: "POST",
        body: {
          device_id: form.device_id,
          card_uid: cardUid,
          event_id: form.event_id || `sim-${Date.now()}`,
        },
      });
      setResult(response);
      setForm((current) => ({ ...current, event_id: "" }));
      if (response.result_code === "VERIFICATION_PENDING" && response.session_id) {
        const detail = await api(`/api/v1/verification/${response.session_id}`);
        setStudent(detail);
        setCameraOpen(true);
      }
    } catch (err) {
      setError(err.message);
    }
  }

  async function verifyBlob(blob) {
    if (!result?.session_id) return;
    const body = new FormData();
    body.append("image", blob, "webcam.jpg");
    try {
      const response = await api(`/api/v1/verification/${result.session_id}/image`, { method: "POST", body });
      setResult(response);
      setCameraOpen(false);
      const detail = await api(`/api/v1/verification/${result.session_id}`);
      setStudent(detail);
    } catch (err) {
      setError(err.message);
      setCameraOpen(false);
    }
  }

  if (enabled === null && !error) return <p className="text-sm text-slate-500">Checking development tools…</p>;
  if (!enabled) {
    return (
      <div className="space-y-3">
        <h1 className="text-2xl font-semibold">Development Simulation</h1>
        <Banner kind="info">{DISABLED}</Banner>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.14em] text-amber-800">Development Simulation</p>
        <h1 className="text-2xl font-semibold">Development Simulation</h1>
        <p className="text-sm text-slate-500">
          This is not a hardware device. An administrator session calls the same attendance service as a scanner. It does not use or reveal a device API key, and it does not accept a student id.
        </p>
      </div>
      <Banner>{error}</Banner>
      <form onSubmit={scan} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2">
        <Field label="Registered device (classroom)">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={form.device_id} onChange={(event) => setForm({ ...form, device_id: event.target.value })} required>
            <option value="">Select</option>
            {devices.map((device) => (
              <option key={device.id} value={device.device_id}>
                {device.device_id} · {device.classroom_code || "no classroom"}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Registered card">
          <select
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            value={form.card_choice}
            onChange={(event) => setForm({ ...form, card_choice: event.target.value, card_uid: event.target.value })}
          >
            <option value="">Type a UID instead</option>
            {cards.map((card) => (
              <option key={card.id} value={card.card_uid}>
                {card.card_uid} · {card.student_name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Or enter a UID">
          <TextInput value={form.card_uid} onChange={(event) => setForm({ ...form, card_uid: event.target.value, card_choice: "" })} required={!form.card_choice} />
        </Field>
        <Field label="Event id (optional)">
          <TextInput value={form.event_id} onChange={(event) => setForm({ ...form, event_id: event.target.value })} />
        </Field>
        <div>
          <Button type="submit">Simulate RFID scan</Button>
        </div>
      </form>
      {student && result?.result_code === "VERIFICATION_PENDING" && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <h2 className="font-semibold">Card holder</h2>
          <p className="mt-1">
            {student.student_name} · {student.student_number}
          </p>
          <p className="text-slate-600">
            {student.course_name || "Course"} · {student.school_class_name || "Class"} · {student.classroom_name || "Classroom"}
          </p>
          <p className="text-slate-500">Scan time {student.rfid_scanned_at_local} (school timezone). The browser clock is not the attendance time.</p>
        </section>
      )}
      {cameraOpen && result?.result_code === "VERIFICATION_PENDING" && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4">
          <WebcamCapture onCapture={verifyBlob} onClose={() => setCameraOpen(false)} />
        </section>
      )}
      {result && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <span className={`rounded-full px-2 py-0.5 text-xs ${badgeClass(result.result_code)}`}>{result.result_code}</span>
          <p className="mt-2">{result.display_message}</p>
          <p className="mt-1 text-slate-600">{RESULT_HELP[result.result_code]}</p>
          <p className="mt-1 text-slate-500">
            Session {result.session_id || "none"} · attendance created: {String(result.attendance_created)}
          </p>
        </section>
      )}
    </div>
  );
}

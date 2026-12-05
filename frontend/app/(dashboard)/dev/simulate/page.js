"use client";

import { useEffect, useState } from "react";
import WebcamCapture from "../../../../components/WebcamCapture";
import { Banner, Button, Field, TextInput } from "../../../../components/ui";
import { api } from "../../../../lib/api";
import { formatShortCode } from "../../../../lib/codes.mjs";
import { describeRequestError } from "../../../../lib/clientErrors.mjs";
import { RESULT_HELP, badgeClass } from "../../../../lib/results";

const DISABLED =
  "Development RFID simulation is disabled. Add or change this line in backend/.env: DEV_RFID_SIMULATION=true. Then restart the API. Do not enable it when ENVIRONMENT=production; production ignores this flag.";

export default function SimulatePage() {
  const [enabled, setEnabled] = useState(null);
  const [devices, setDevices] = useState([]);
  const [cards, setCards] = useState([]);
  const [form, setForm] = useState({ device_id: "", card_uid: "", card_choice: "", event_id: "" });
  const [result, setResult] = useState(null);
  const [student, setStudent] = useState(null);
  const [error, setError] = useState("");
  const [cameraOpen, setCameraOpen] = useState(false);
  const [busy, setBusy] = useState(false);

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
      .catch((err) => setError(describeRequestError(err)));
  }, []);

  useEffect(() => () => setCameraOpen(false), []);

  async function scan(event) {
    event.preventDefault();
    setError("");
    setStudent(null);
    setCameraOpen(false);
    setBusy(true);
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
      if (response.session_id) {
        const detail = await api(`/api/v1/verification/${response.session_id}`);
        setStudent(detail);
      }
      if (response.result_code === "VERIFICATION_PENDING" && response.session_id) {
        setCameraOpen(true);
      }
    } catch (err) {
      setError(describeRequestError(err));
    } finally {
      setBusy(false);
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
      setError(describeRequestError(err));
      throw err;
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
        <p className="mt-1 text-sm text-slate-600">
          An administrator session calls the same attendance service as a scanner. The page does not send a student id, does not use a device API key, and does not insert attendance by itself.
        </p>
      </div>
      <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-600">
        <li>Select a registered device and a registered card, or type the card UID.</li>
        <li>Simulate the RFID scan and read the server response.</li>
        <li>Confirm the student the server derived from that card.</li>
        <li>Open the laptop camera, hold still through the countdown, and capture one fresh frame.</li>
        <li>The server verifies that image. Attendance is saved only when both checks succeed.</li>
      </ol>
      <Banner>{error}</Banner>
      <form onSubmit={scan} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-2">
        <Field label="Registered device">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={form.device_id} onChange={(event) => setForm({ ...form, device_id: event.target.value })} required>
            <option value="">Select</option>
            {devices.map((device) => (
              <option key={device.id} dir="ltr" value={device.device_id}>
                {device.device_id} · {device.classroom_code ? formatShortCode(device.classroom_code) : "no classroom"}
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
          <Button type="submit" disabled={busy}>{busy ? "Scanning…" : "Simulate RFID scan"}</Button>
        </div>
      </form>
      {student && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <h2 className="font-semibold">Student from the card</h2>
          <p className="mt-1 text-slate-500">Returned by the server. This page did not choose the attendance subject.</p>
          <p className="mt-2 font-medium text-slate-900">
            {student.student_name} · {student.student_number}
          </p>
          <p className="text-slate-600" dir="ltr">
            {student.course_name || "Course"} · {student.school_class_name || "Class"} · {student.classroom_name || "Classroom"}
          </p>
          <p className="text-slate-500">Scan time {student.rfid_scanned_at_local || "recorded by the server"} (campus timezone). The browser clock is not the attendance time.</p>
        </section>
      )}
      {cameraOpen && result?.result_code === "VERIFICATION_PENDING" && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4">
          <h2 className="mb-2 font-semibold">Laptop camera</h2>
          <WebcamCapture onCapture={verifyBlob} onClose={() => setCameraOpen(false)} />
        </section>
      )}
      {result && (
        <section className="space-y-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full px-2 py-0.5 text-xs ${badgeClass(result.result_code)}`}>{result.result_code}</span>
            <span className="text-slate-500">Server response</span>
          </div>
          <p>{result.display_message}</p>
          <p className="text-slate-600">{RESULT_HELP[result.result_code]}</p>
          <Banner kind={result.attendance_created ? "success" : "info"}>
            {result.attendance_created
              ? "Attendance was saved. The server recorded it only after the RFID card and the face check both succeeded."
              : "No attendance record was saved."}
          </Banner>
          <p className="text-slate-500">
            Session {result.session_id || "none"} · scanned_at {result.scanned_at || "not returned"}
          </p>
          <pre className="overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-100">{JSON.stringify(result, null, 2)}</pre>
        </section>
      )}
    </div>
  );
}

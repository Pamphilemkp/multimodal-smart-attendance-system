"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useSession } from "../../../components/Session";
import { Banner, Button, Panel } from "../../../components/ui";
import { api } from "../../../lib/api";
import { describeRequestError } from "../../../lib/clientErrors.mjs";

const STATUS_STYLE = {
  ok: "bg-emerald-100 text-emerald-900",
  warn: "bg-amber-100 text-amber-900",
  fail: "bg-rose-100 text-rose-900",
  info: "bg-sky-100 text-sky-900",
  off: "bg-slate-200 text-slate-700",
  unknown: "bg-slate-200 text-slate-700",
};

function when(value) {
  return value ? new Date(value).toLocaleString() : "never";
}

export default function DiagnosticsPage() {
  const user = useSession();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api("/api/v1/system/diagnostics")
      .then((payload) => {
        setError("");
        setData(payload);
      })
      .catch((err) => setError(describeRequestError(err)));
  }, []);

  useEffect(() => {
    if (user.role === "administrator") load();
  }, [user.role, load]);

  if (user.role !== "administrator") return <Banner>System diagnostics are for administrators.</Banner>;
  if (error) return <Banner>{error}</Banner>;
  if (!data) return <p className="text-sm text-slate-500">Running checks…</p>;

  return (
    <div className="space-y-5" data-testid="diagnostics">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">System diagnostics</h1>
          <p className="text-sm text-slate-500">
            Environment {data.environment}. Checked {when(data.generated_at)}. A line reads OK only when its check passed.
          </p>
        </div>
        <Button tone="quiet" onClick={load}>Run checks again</Button>
      </div>

      {data.warnings.length > 0 && (
        <Banner kind="info">
          <p className="font-medium">Configuration warnings</p>
          <ul className="mt-1 list-disc pl-5">
            {data.warnings.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </Banner>
      )}

      <Panel title="Checks">
        <ul className="divide-y divide-slate-100 text-sm">
          {data.checks.map((item) => (
            <li key={item.name} className="flex flex-wrap items-center gap-3 py-2">
              <span className={`w-16 rounded-full px-2 py-0.5 text-center text-xs font-semibold uppercase ${STATUS_STYLE[item.status] || STATUS_STYLE.unknown}`}>{item.status}</span>
              <span className="w-56 font-medium text-slate-900">{item.name}</span>
              <span className="text-slate-600">{item.detail}</span>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel title="Database">
        <p className="text-sm text-slate-700">
          {data.database.dialect}. Migration {data.migrations.current || "unknown"} (code expects {data.migrations.head || "unknown"}).
          {data.database.journal_mode ? ` Journal mode ${data.database.journal_mode}.` : ""}
        </p>
        {data.database.missing_indexes?.length > 0 && (
          <ul className="mt-2 list-disc pl-5 text-sm text-amber-900">
            {data.database.missing_indexes.map((item) => (
              <li key={item.name}>{item.name}: {item.rule} (missing, usually because existing rows break the rule)</li>
            ))}
          </ul>
        )}
      </Panel>

      <Panel title="Face recognition">
        <p className="text-sm text-slate-700">
          {data.recognition.adapter} / {data.recognition.model}. {data.recognition.message}
        </p>
        <p className="text-sm text-slate-600">
          Cosine threshold {data.recognition.cosine_threshold} ({data.recognition.threshold_note}). Active face templates: {data.recognition.active_templates}.
        </p>
      </Panel>

      <Panel title="Demo data">
        <p className="text-sm text-slate-700">{data.demo.message} DEMO students here: {data.demo.demo_students}. Other students: {data.demo.other_students}.</p>
      </Panel>

      <Panel title="Devices">
        {data.devices.length === 0 ? (
          <p className="text-sm text-slate-500">No devices registered.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr><th className="py-1 pr-3">Device</th><th className="pr-3">Kind</th><th className="pr-3">State</th><th className="pr-3">Room</th><th className="pr-3">Last authenticated call</th><th>Last heartbeat</th></tr>
              </thead>
              <tbody>
                {data.devices.map((item) => (
                  <tr key={item.id} className="border-t border-slate-100">
                    <td className="py-1 pr-3" dir="ltr">{item.device_id}</td>
                    <td className="pr-3">{item.device_mode === "simulation" ? "Simulation" : "Physical"}</td>
                    <td className="pr-3">{item.is_active ? item.link_state : "inactive"}</td>
                    <td className="pr-3">{item.classroom_name || "none"}</td>
                    <td className="pr-3">{when(item.last_seen_at)}</td>
                    <td>{when(item.last_heartbeat_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <div className="grid gap-4 md:grid-cols-2">
        <Panel title="Recent scans">
          <ul className="space-y-1 text-sm" dir="ltr">
            {data.recent_events.length === 0 && <li className="text-slate-500">None yet.</li>}
            {data.recent_events.map((item) => (
              <li key={item.id}>{when(item.created_at)} · {item.device_id} · {item.event_type} · {item.result_code || "pending"}</li>
            ))}
          </ul>
        </Panel>
        <Panel title="Recent rejected attempts">
          <ul className="space-y-1 text-sm" dir="ltr">
            {data.recent_rejected.length === 0 && <li className="text-slate-500">None.</li>}
            {data.recent_rejected.map((item) => (
              <li key={`${item.source}-${item.id}`}>{when(item.created_at)} · {item.device_id} · {item.result_code}</li>
            ))}
          </ul>
        </Panel>
      </div>
      <p className="text-sm text-slate-600">Attendance rows saved in the last 24 hours: {data.attendance_last_24h}. Open sessions: {data.open_sessions}.</p>

      <Panel title="Go to">
        <div className="flex flex-wrap gap-2 text-sm">
          {data.links.map((item) => (
            <Link key={item.href} className="rounded-lg bg-white px-3 py-1.5 text-teal-800 ring-1 ring-slate-300 hover:bg-slate-50" href={item.href}>
              {item.label}
            </Link>
          ))}
        </div>
      </Panel>
    </div>
  );
}

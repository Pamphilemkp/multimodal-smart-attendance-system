"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { badgeClass, explainResult } from "../../../lib/results";
import { Avatar, Banner, Button, Empty, Pager, PageHeader, Panel, Segmented, SelectInput, StatTile, StatusPill, TextInput } from "../../../components/ui";

const DOT = { ok: "bg-emerald-500", warn: "bg-amber-500", fail: "bg-rose-500", unknown: "bg-slate-400" };

function overall(device) {
  if (device.ready_for_attendance) return { tone: "ok", label: "Ready for attendance" };
  if (device.ready_to_communicate) return { tone: "warn", label: "Connected, no open lesson" };
  if (device.checks.some((check) => check.key === "board" && check.state === "ok")) return { tone: "warn", label: "Partly ready" };
  return { tone: "fail", label: "Not connected" };
}

function DeviceCard({ device }) {
  const state = overall(device);
  return (
    <Panel>
      <div className="mb-3 space-y-2">
        <StatusPill tone={state.tone}>{state.label}</StatusPill>
        <h3 className="text-base font-semibold leading-snug text-slate-900">{device.name}</h3>
        <p className="text-xs text-slate-500" dir="ltr">
          {device.device_id}
          {device.classroom_name ? ` · Room ${device.classroom_name}` : ""}
          {device.school_class_code ? ` · ${device.school_class_code}` : ""}
        </p>
      </div>
      <ul className="space-y-2.5 text-sm">
        {device.checks.map((check) => (
          <li key={check.key} className="flex items-start gap-2.5">
            <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${DOT[check.state] || DOT.unknown}`} aria-hidden="true" />
            <span className="min-w-0">
              <span className="font-medium text-slate-800">{check.label}</span>
              <span className="block text-slate-500">{check.detail}</span>
            </span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function ScanStudent({ row }) {
  if (!row.known) {
    return (
      <div className="flex items-center gap-2">
        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-rose-100 text-sm font-semibold text-rose-700" aria-hidden="true">?</span>
        <div>
          <p className="font-medium text-rose-800">Unknown card</p>
          <p className="text-xs text-slate-500">Not assigned to an active student</p>
        </div>
      </div>
    );
  }
  return (
    <div className="flex items-center gap-2">
      <Avatar studentId={row.student_id} name={row.student_name} size={36} />
      <div className="min-w-0">
        <p className="truncate font-medium text-slate-900">{row.student_name}</p>
        <p className="text-xs text-slate-500" dir="ltr">{row.student_number}</p>
      </div>
    </div>
  );
}

function Result({ row }) {
  return (
    <div>
      <span className={`rounded-full px-2 py-0.5 text-xs ${badgeClass(row.result_code)}`}>{row.result_code || "—"}</span>
      <p className="mt-1 text-xs text-slate-600">{explainResult(row.result_code, row.result_message)}</p>
    </div>
  );
}

export default function PhysicalLogPage() {
  const [ready, setReady] = useState(null);
  const [summary, setSummary] = useState(null);
  const [log, setLog] = useState(null);
  const [filters, setFilters] = useState({ device_id: "", known: "", on_date: "" });
  const [page, setPage] = useState(1);
  const [live, setLive] = useState(true);
  const [updated, setUpdated] = useState("");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");

  const load = useCallback(async () => {
    const params = new URLSearchParams({ source: "physical", page: String(page), page_size: "20" });
    Object.entries(filters).forEach(([key, value]) => value && params.set(key, value));
    try {
      const [r, s, l] = await Promise.all([
        api("/api/v1/physical/readiness"),
        api("/api/v1/physical/summary"),
        api(`/api/v1/physical/scans?${params.toString()}`),
      ]);
      setReady(r.devices);
      setSummary(s);
      setLog(l);
      setUpdated(new Date().toLocaleTimeString());
      setError("");
    } catch (err) {
      setError(err.message);
    }
  }, [filters, page]);

  useEffect(() => {
    const first = setTimeout(load, 0);
    return () => clearTimeout(first);
  }, [load]);

  useEffect(() => {
    if (!live) return undefined;
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [live, load]);

  async function copy(uid) {
    try {
      await navigator.clipboard.writeText(uid);
      setCopied(uid);
      setTimeout(() => setCopied(""), 1500);
    } catch {
      setCopied("");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Physical log"
        subtitle="Taps from the real card reader and camera board. Laptop simulator taps are never listed here."
        actions={
          <>
            <StatusPill tone={live ? "ok" : "unknown"}>
              <span className={`h-2 w-2 rounded-full ${live ? "live-dot bg-emerald-500" : "bg-slate-400"}`} aria-hidden="true" />
              {live ? "Live" : "Paused"}{updated ? ` · ${updated}` : ""}
            </StatusPill>
            <Button tone="quiet" onClick={() => setLive((value) => !value)}>{live ? "Pause" : "Resume"}</Button>
            <Button tone="quiet" onClick={load}>Refresh</Button>
          </>
        }
      />
      <Banner>{error}</Banner>

      <section aria-label="Device readiness" className="space-y-3">
        <h2 className="text-lg font-semibold text-slate-900">Is the board ready?</h2>
        {ready && ready.length === 0 && (
          <Empty>
            No physical device yet. Create one on the <Link className="text-teal-800 underline" href="/devices">Devices page</Link> with Mode set to Physical device.
          </Empty>
        )}
        {ready && ready.length > 0 && (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {ready.map((device) => <DeviceCard key={device.device_id} device={device} />)}
          </div>
        )}
        <p className="text-xs text-slate-500">
          The board is judged by its heartbeat (sent every 30 seconds) and by calls accepted with its key. The camera is only proven by the first photo that reaches the server.
        </p>
      </section>

      {summary && (
        <section aria-label="Today" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile label="Taps today" value={summary.scans} tone="teal" />
          <StatTile label="Known cards" value={summary.known} tone="emerald" />
          <StatTile label="Unknown cards" value={summary.unknown} tone="rose" />
          <StatTile label="Attendance marked" value={summary.attendance_marked} tone="amber" />
        </section>
      )}

      <section aria-label="Scan log" className="space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <h2 className="mr-auto text-lg font-semibold text-slate-900">Scan log</h2>
          <div className="w-44">
            <SelectInput aria-label="Device" value={filters.device_id} onChange={(event) => { setPage(1); setFilters({ ...filters, device_id: event.target.value }); }}>
              <option value="">All devices</option>
              {(ready || []).map((device) => <option key={device.device_id} value={device.device_id}>{device.name}</option>)}
            </SelectInput>
          </div>
          <div className="w-40">
            <TextInput type="date" aria-label="Date" value={filters.on_date} onChange={(event) => { setPage(1); setFilters({ ...filters, on_date: event.target.value }); }} />
          </div>
          <Segmented
            label="Card"
            value={filters.known}
            onChange={(value) => { setPage(1); setFilters({ ...filters, known: value }); }}
            options={[{ value: "", label: "All" }, { value: "known", label: "Known" }, { value: "unknown", label: "Unknown" }]}
          />
        </div>
        {log && log.items.length === 0 && <Empty>No physical taps for this filter yet. Tap a card on the board and this list updates by itself.</Empty>}
        {log && log.items.length > 0 && (
          <>
            <div className="hidden overflow-hidden rounded-2xl border border-[#e6dfd2] bg-white shadow-sm md:block">
              <table className="min-w-full text-sm" data-testid="physical-table">
                <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr><th className="px-4 py-3">Time</th><th className="px-4 py-3">Device</th><th className="px-4 py-3">Card UID</th><th className="px-4 py-3">Student</th><th className="px-4 py-3">Result</th><th className="px-4 py-3">Attendance</th></tr>
                </thead>
                <tbody>
                  {log.items.map((row) => (
                    <tr key={row.id} className="border-t border-slate-100 align-top">
                      <td className="whitespace-nowrap px-4 py-3">{row.scanned_at_local}</td>
                      <td className="px-4 py-3"><span dir="ltr">{row.device_name}</span></td>
                      <td className="px-4 py-3">
                        {row.card_uid ? (
                          <button type="button" onClick={() => copy(row.card_uid)} className="rounded-md bg-slate-100 px-2 py-1 font-mono text-xs hover:bg-slate-200" title="Copy the UID" dir="ltr">
                            {copied === row.card_uid ? "copied" : row.card_uid}
                          </button>
                        ) : "—"}
                      </td>
                      <td className="px-4 py-3"><ScanStudent row={row} /></td>
                      <td className="px-4 py-3"><Result row={row} /></td>
                      <td className="px-4 py-3">{row.attendance_created ? <StatusPill tone="ok">Marked</StatusPill> : <StatusPill tone="unknown">Not marked</StatusPill>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <ul className="space-y-3 md:hidden" data-testid="physical-cards">
              {log.items.map((row) => (
                <li key={row.id} className="rounded-2xl border border-[#e6dfd2] bg-white p-4 shadow-sm">
                  <div className="flex items-start justify-between gap-3">
                    <ScanStudent row={row} />
                    {row.attendance_created ? <StatusPill tone="ok">Marked</StatusPill> : <StatusPill tone="unknown">Not marked</StatusPill>}
                  </div>
                  <div className="mt-3"><Result row={row} /></div>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                    <span>{row.scanned_at_local} · <span dir="ltr">{row.device_name}</span></span>
                    {row.card_uid && (
                      <button type="button" onClick={() => copy(row.card_uid)} className="rounded-md bg-slate-100 px-2 py-1 font-mono hover:bg-slate-200" dir="ltr">
                        {copied === row.card_uid ? "copied" : row.card_uid}
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
            <Pager page={log.page} pages={log.pages} total={log.total} label="taps" onPage={setPage} />
          </>
        )}
        <p className="text-xs text-slate-500">
          To give an unknown card to a student: tap the UID to copy it, then open Students, the student, RFID card, paste it in Card UID and click Assign card.
        </p>
      </section>
    </div>
  );
}

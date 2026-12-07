"use client";

import { useEffect, useState } from "react";
import ActivityRow from "../../../components/ActivityRow";
import { api } from "../../../lib/api";
import { formatSchoolDateTime } from "../../../lib/activity.mjs";
import { badgeClass, explainResult } from "../../../lib/results";
import { Banner, Empty, Pager } from "../../../components/ui";

export default function ActivityPage() {
  const [tab, setTab] = useState("audit");
  const [audit, setAudit] = useState(null);
  const [failures, setFailures] = useState(null);
  const [timeZone, setTimeZone] = useState("Asia/Nicosia");
  const [error, setError] = useState("");

  const [auditPage, setAuditPage] = useState(1);
  const [failurePage, setFailurePage] = useState(1);

  useEffect(() => {
    api("/api/v1/settings")
      .then((settings) => { if (settings?.school_timezone) setTimeZone(settings.school_timezone); })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    api(`/api/v1/audit-logs?page_size=15&page=${auditPage}`).then(setAudit).catch((err) => setError(err.message));
  }, [auditPage]);

  useEffect(() => {
    api(`/api/v1/activity/failures?page_size=15&page=${failurePage}`).then(setFailures).catch((err) => setError(err.message));
  }, [failurePage]);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Activity</h1>
      <Banner>{error}</Banner>
      <div className="flex gap-2">
        <button type="button" className={`rounded-lg px-3 py-1.5 text-sm ${tab === "audit" ? "bg-teal-800 text-white" : "bg-white"}`} onClick={() => setTab("audit")}>Staff audit</button>
        <button type="button" className={`rounded-lg px-3 py-1.5 text-sm ${tab === "failures" ? "bg-teal-800 text-white" : "bg-white"}`} onClick={() => setTab("failures")}>Verification failures</button>
      </div>
      {tab === "audit" && audit && audit.items.length === 0 && <Empty>No audit events yet.</Empty>}
      {tab === "audit" && audit && audit.items.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-2xl border border-[#e6dfd2] bg-white px-4 text-sm">
          {audit.items.map((item) => (
            <ActivityRow key={item.id} item={item} timeZone={timeZone} />
          ))}
        </ul>
      )}
      {tab === "audit" && audit && <Pager page={audit.page} pages={audit.pages} total={audit.total} label="events" onPage={setAuditPage} />}
      {tab === "failures" && failures && failures.items.length === 0 && <Empty>No failed verification attempts.</Empty>}
      {tab === "failures" && failures && failures.items.length > 0 && (
        <ul className="space-y-3">
          {failures.items.map((item, index) => (
            <li key={`${item.session_id || "event"}-${index}`} className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
              <span className={`rounded-full px-2 py-0.5 text-xs ${badgeClass(item.result_code)}`}>{item.result_code}</span>
              <p className="mt-2">{explainResult(item.result_code, item.message)}</p>
              <p className="mt-1 text-slate-700" dir="ltr" style={{ unicodeBidi: "isolate" }}>{item.device_id || "No device"}</p>
              <FailureTime value={item.created_at} timeZone={timeZone} />
            </li>
          ))}
        </ul>
      )}
      {tab === "failures" && failures && <Pager page={failures.page} pages={failures.pages} total={failures.total} label="failed attempts" onPage={setFailurePage} />}
    </div>
  );
}

function FailureTime({ value, timeZone }) {
  const when = formatSchoolDateTime(value, timeZone);
  if (!when) return <p className="mt-1 text-slate-500">Time unavailable</p>;
  return (
    <p className="mt-1 flex flex-wrap items-baseline gap-x-2 text-slate-500">
      <time dateTime={String(value)}>{when.date}</time>
      <span aria-hidden="true">·</span>
      <time dateTime={String(value)}>{when.time}</time>
    </p>
  );
}

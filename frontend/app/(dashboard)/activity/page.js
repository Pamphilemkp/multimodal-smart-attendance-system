"use client";

import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { RESULT_HELP, badgeClass } from "../../../lib/results";
import { Banner, Empty } from "../../../components/ui";

export default function ActivityPage() {
  const [tab, setTab] = useState("audit");
  const [audit, setAudit] = useState(null);
  const [failures, setFailures] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api("/api/v1/audit-logs?page_size=50"), api("/api/v1/activity/failures?page_size=50")])
      .then(([logs, failed]) => {
        setAudit(logs);
        setFailures(failed);
      })
      .catch((err) => setError(err.message));
  }, []);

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
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500"><tr><th className="px-3 py-2">When</th><th className="px-3 py-2">Actor</th><th className="px-3 py-2">Action</th><th className="px-3 py-2">Target</th></tr></thead>
            <tbody>
              {audit.items.map((item) => (
                <tr key={item.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">{item.created_at?.replace("T", " ").slice(0, 19)}</td>
                  <td className="px-3 py-2">{item.actor_name || "system"}</td>
                  <td className="px-3 py-2">{item.action}</td>
                  <td className="px-3 py-2">{item.entity_type} {item.entity_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {tab === "failures" && failures && failures.items.length === 0 && <Empty>No failed verification attempts.</Empty>}
      {tab === "failures" && failures && failures.items.length > 0 && (
        <ul className="space-y-3">
          {failures.items.map((item, index) => (
            <li key={`${item.session_id || "event"}-${index}`} className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
              <span className={`rounded-full px-2 py-0.5 text-xs ${badgeClass(item.result_code)}`}>{item.result_code}</span>
              <p className="mt-2">{RESULT_HELP[item.result_code] || item.message}</p>
              <p className="mt-1 text-slate-500">{item.device_id || "No device"} · {item.created_at?.replace("T", " ").slice(0, 19)}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

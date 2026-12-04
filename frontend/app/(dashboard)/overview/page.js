"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "../../../lib/api";
import { RESULT_HELP, badgeClass } from "../../../lib/results";
import { Banner, Empty, Panel } from "../../../components/ui";

export default function OverviewPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/v1/dashboard/summary")
      .then(setData)
      .catch((err) => setError(err.message));
  }, []);

  if (error) return <Banner>{error}</Banner>;
  if (!data) return <p className="text-sm text-slate-500">Loading today&apos;s numbers…</p>;

  const cards = [
    ["Active students", data.active_student_count],
    ["RFID cards", data.rfid_card_count],
    ["Face profiles", data.face_profile_count],
    ["Classrooms", data.active_classroom_count],
    ["Active devices", data.active_device_count],
    ["Seen recently", data.devices_seen_recently],
    ["Verified today", data.today_verified_attendance],
    ["Manual today", data.today_manual_attendance],
    ["Failed attempts", data.today_failed_attempts],
  ];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Today</h1>
        <p className="text-sm text-slate-500">
          {data.school_today} · {data.timezone}. A device row is not treated as online; “seen recently” uses the last successful device call.
        </p>
      </div>
      <Banner kind={data.recognition_operational ? "success" : "info"}>{data.recognition_message}</Banner>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {cards.map(([label, value]) => (
          <div key={label} className="rounded-2xl border border-[#e6dfd2] bg-white px-4 py-3">
            <p className="text-sm text-slate-500">{label}</p>
            <p className="mt-1 text-3xl font-semibold text-slate-900">{value}</p>
          </div>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Recent staff activity">
          {data.recent_activity.length === 0 ? (
            <Empty>No staff actions yet.</Empty>
          ) : (
            <ul className="space-y-2 text-sm">
              {data.recent_activity.map((item) => (
                <li key={item.id} className="flex justify-between gap-3 border-b border-slate-100 pb-2">
                  <span>
                    <span className="font-medium">{item.action}</span>
                    <span className="text-slate-500"> · {item.actor_name || "system"}</span>
                  </span>
                  <span className="text-slate-500">{item.created_at?.replace("T", " ").slice(0, 16)}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="Recent verification failures" action={<Link className="text-sm text-teal-800" href="/activity">Open activity</Link>}>
          {data.recent_failures.length === 0 ? (
            <Empty>No failed checks yet.</Empty>
          ) : (
            <ul className="space-y-3 text-sm">
              {data.recent_failures.map((item, index) => (
                <li key={`${item.source}-${item.session_id || index}`}>
                  <span className={`rounded-full px-2 py-0.5 text-xs ${badgeClass(item.result_code)}`}>{item.result_code}</span>
                  <p className="mt-1 text-slate-600">{RESULT_HELP[item.result_code] || item.message}</p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}

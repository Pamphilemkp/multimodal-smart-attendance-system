"use client";

import { activityDescription, activityIconKind, activityTitle, formatSchoolDateTime } from "../lib/activity.mjs";

const ICON = {
  auth: "M12 12a4 4 0 1 0-4-4 4 4 0 0 0 4 4Zm-7 8a7 7 0 0 1 14 0",
  recognition: "M4 12a8 8 0 0 1 13.7-5.6M20 12a8 8 0 0 1-13.7 5.6M8 4v4H4M16 20v-4h4",
  rfid: "M4 8h16v10H4zM8 8V6a4 4 0 0 1 8 0v2",
  face: "M8 10h.01M16 10h.01M8 16c1.2 1 2.5 1.5 4 1.5S14.8 17 16 16M7 4h10a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V7a3 3 0 0 1 3-3z",
  session: "M7 4v2M17 4v2M5 8h14M6 6h12a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z",
  default: "M12 8v5M12 16h.01",
};

export default function ActivityRow({ item, timeZone = "Asia/Nicosia" }) {
  const title = activityTitle(item.action);
  const description = activityDescription(item);
  const when = formatSchoolDateTime(item.created_at, timeZone || "Asia/Nicosia");
  const kind = activityIconKind(item.action);
  return (
    <li className="flex gap-3 py-3">
      <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-teal-50 text-teal-800" aria-hidden="true">
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8">
          <path d={ICON[kind] || ICON.default} strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
      <div className="min-w-0 flex-1">
        <p className="font-medium text-slate-900">{title}</p>
        <p className="break-words text-slate-800">{item.actor_name || "System"}</p>
        {when ? (
          <p className="mt-0.5 flex flex-wrap items-baseline gap-x-2 text-slate-500">
            <time dateTime={String(item.created_at)}>{when.date}</time>
            <span aria-hidden="true">·</span>
            <time dateTime={String(item.created_at)}>{when.time}</time>
          </p>
        ) : (
          <p className="mt-0.5 text-slate-500">Time unavailable</p>
        )}
        {description ? (
          <p className="mt-1 break-words text-slate-600" dir="ltr" style={{ unicodeBidi: "isolate" }}>
            {description}
          </p>
        ) : null}
      </div>
    </li>
  );
}

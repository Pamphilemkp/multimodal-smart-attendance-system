"use client";

import { Avatar } from "./ui";
import { SCHOOL_NAME, SCHOOL_SHORT } from "../lib/branding.mjs";

// A university ID card. Registered cards carry the student; unknown cards carry no picture.
export default function RfidCardArt({ uid, title, subtitle, studentId, department, faceEnrolled, registered, selected, dragging, onSelect, onDragStart, onDragEnd, disabled }) {
  const tone = registered
    ? "from-teal-800 via-teal-700 to-emerald-600 text-white"
    : "from-slate-600 via-slate-500 to-slate-400 text-white";
  return (
    <div
      role="button"
      tabIndex={0}
      draggable={!disabled}
      data-card-uid={uid}
      aria-label={`${registered ? "Student card" : "Unregistered card"} ${uid}, ${title}`}
      aria-pressed={Boolean(selected)}
      onClick={() => !disabled && onSelect?.(uid)}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          if (!disabled) onSelect?.(uid);
        }
      }}
      onDragStart={(event) => {
        event.dataTransfer.setData("text/plain", uid);
        event.dataTransfer.effectAllowed = "copy";
        onDragStart?.(uid);
      }}
      onDragEnd={() => onDragEnd?.()}
      className={`group relative aspect-[1.586/1] w-full cursor-grab select-none overflow-hidden rounded-2xl bg-gradient-to-br p-2.5 shadow-md outline-none transition active:cursor-grabbing ${tone} ${selected ? "ring-4 ring-amber-300" : "ring-1 ring-black/10 hover:-translate-y-0.5 hover:shadow-xl focus-visible:ring-4 focus-visible:ring-sky-300"} ${dragging ? "opacity-40" : ""} ${disabled ? "opacity-60" : ""}`}
    >
      <div className="pointer-events-none absolute -right-8 -top-8 h-28 w-28 rounded-full bg-white/10" />
      <div className="pointer-events-none absolute -bottom-10 -left-6 h-28 w-28 rounded-full bg-black/10" />
      <div className="relative flex h-full flex-col justify-between">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-1.5">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-white text-[9px] font-extrabold text-teal-900">{SCHOOL_SHORT}</span>
            <span className="truncate text-[8px] font-semibold uppercase leading-tight tracking-wide text-white/90">{SCHOOL_NAME}</span>
          </div>
          <svg viewBox="0 0 24 24" className="h-5 w-5 shrink-0 text-white/80" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
            <path d="M8 8a6 6 0 0 1 0 8M12 5a10 10 0 0 1 0 14M16 2a14 14 0 0 1 0 20" />
          </svg>
        </div>
        <div className="flex items-center gap-2.5">
          {registered ? (
            <Avatar studentId={studentId} name={title} size={40} />
          ) : (
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-white/20 text-xl font-semibold text-white/90" aria-hidden="true">?</span>
          )}
          <div className="min-w-0">
            <p className="truncate text-[13px] font-semibold leading-tight" dir="ltr">{title}</p>
            <p className="truncate text-[11px] text-white/85" dir="ltr">{subtitle}</p>
            <p className="truncate text-[10px] text-white/75">{department || "Department not set"}</p>
          </div>
        </div>
        <div className="flex items-end justify-between gap-2">
          <span className="h-5 w-7 rounded-[4px] bg-gradient-to-br from-amber-200 to-amber-400 ring-1 ring-black/20" aria-hidden="true" />
          <span className="font-mono text-[11px] tracking-[0.18em] text-white/95" dir="ltr">{uid}</span>
          {registered && (
            <span className={`rounded-full px-1.5 py-0.5 text-[9px] font-semibold ${faceEnrolled ? "bg-emerald-300/90 text-emerald-950" : "bg-amber-200/90 text-amber-950"}`}>
              {faceEnrolled ? "FACE ✓" : "NO FACE"}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

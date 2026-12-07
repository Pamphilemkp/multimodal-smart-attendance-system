"use client";

import { Avatar } from "./ui";
import { SCHOOL_NAME, SCHOOL_SHORT } from "../lib/branding.mjs";

// A grey university student ID card. Everything is sized in container units, so it scales to any column width.
export default function RfidCardArt({ uid, title, subtitle, studentId, department, faceEnrolled, registered, selected, dragging, onSelect, onDragStart, onDragEnd, disabled }) {
  return (
    <div className="[container-type:inline-size]">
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
        className={`relative aspect-[1.586/1] w-full cursor-grab select-none overflow-hidden rounded-[4.5cqw] bg-gradient-to-br from-zinc-100 via-zinc-200 to-zinc-300 text-zinc-800 shadow-md outline-none transition active:cursor-grabbing ${selected ? "ring-4 ring-amber-400" : "ring-1 ring-zinc-400/70 hover:-translate-y-0.5 hover:shadow-xl focus-visible:ring-4 focus-visible:ring-sky-400"} ${dragging ? "opacity-40" : ""} ${disabled ? "opacity-60" : ""}`}
      >
        <div className="pointer-events-none absolute inset-0 opacity-60 [background:repeating-linear-gradient(115deg,transparent_0_2.2cqw,rgba(255,255,255,0.55)_2.2cqw_2.6cqw)]" />
        <div className={`relative flex items-center gap-[2cqw] px-[4cqw] py-[2.2cqw] text-white ${registered ? "bg-[#1d2b4a]" : "bg-zinc-600"}`}>
          <span className="flex h-[8cqw] w-[8cqw] shrink-0 items-center justify-center rounded-full bg-white text-[3.2cqw] font-extrabold text-[#1d2b4a]">{SCHOOL_SHORT}</span>
          <div className="min-w-0 flex-1 leading-tight">
            <p className="truncate text-[3.3cqw] font-bold uppercase tracking-wide">{SCHOOL_NAME}</p>
            <p className="truncate text-[2.5cqw] uppercase tracking-[0.18em] text-white/75">{registered ? "Student identity card" : "Not a registered card"}</p>
          </div>
          <svg viewBox="0 0 24 24" className="h-[6cqw] w-[6cqw] shrink-0 text-white/80" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
            <path d="M8 8a6 6 0 0 1 0 8M12 5a10 10 0 0 1 0 14M16 2a14 14 0 0 1 0 20" />
          </svg>
        </div>
        <div className="relative flex gap-[3.5cqw] px-[4cqw] pt-[3cqw]">
          <div className="h-[27cqw] w-[21cqw] shrink-0 overflow-hidden rounded-[1.2cqw] border border-zinc-400 bg-zinc-100 text-[7cqw]">
            {registered ? (
              <Avatar studentId={studentId} name={title} square fill className="!h-full !w-full !rounded-none !shadow-none !ring-0" />
            ) : (
              <span className="flex h-full w-full flex-col items-center justify-center bg-zinc-200 text-zinc-400">
                <svg viewBox="0 0 24 24" className="h-[11cqw] w-[11cqw]" fill="currentColor" aria-hidden="true"><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7z" /></svg>
                <span className="text-[2.4cqw] font-semibold uppercase tracking-wide">No photo</span>
              </span>
            )}
          </div>
          <div className="min-w-0 flex-1 space-y-[1.2cqw] leading-tight">
            <p className="truncate text-[4.6cqw] font-bold uppercase tracking-tight text-zinc-900" dir="ltr">{title}</p>
            <div>
              <p className="text-[2.3cqw] uppercase tracking-wider text-zinc-500">{registered ? "Student no." : "Card type"}</p>
              <p className="truncate text-[3.4cqw] font-semibold" dir="ltr">{subtitle}</p>
            </div>
            <div>
              <p className="text-[2.3cqw] uppercase tracking-wider text-zinc-500">Department</p>
              <p className="truncate text-[3.2cqw] font-medium">{department || (registered ? "Not set" : "General")}</p>
            </div>
          </div>
        </div>
        <div className="absolute inset-x-0 bottom-0 flex items-center gap-[3cqw] px-[4cqw] pb-[2.4cqw]">
          <span className="h-[6.5cqw] w-[9cqw] shrink-0 rounded-[1cqw] bg-gradient-to-br from-amber-200 via-amber-300 to-amber-500 ring-1 ring-amber-700/40" aria-hidden="true" />
          <span className="font-mono text-[3.2cqw] font-semibold tracking-[0.16em] text-zinc-700" dir="ltr">{uid}</span>
          <span className="h-[5cqw] flex-1 opacity-70 [background:repeating-linear-gradient(90deg,#27272a_0_0.35cqw,transparent_0.35cqw_0.8cqw,#27272a_0.8cqw_1.5cqw,transparent_1.5cqw_2cqw)]" aria-hidden="true" />
          {registered && (
            <span className={`shrink-0 rounded-full px-[2cqw] py-[0.5cqw] text-[2.4cqw] font-bold ${faceEnrolled ? "bg-emerald-600 text-white" : "bg-amber-500 text-amber-950"}`}>{faceEnrolled ? "FACE ✓" : "NO FACE"}</span>
          )}
        </div>
      </div>
    </div>
  );
}

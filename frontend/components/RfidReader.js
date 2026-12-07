"use client";

import { useState } from "react";
import { lcdLines } from "../lib/branding.mjs";

const LED = {
  idle: "bg-emerald-400/30",
  ok: "bg-emerald-400 shadow-[0_0_14px_3px_rgba(52,211,153,0.8)]",
  wait: "bg-amber-300 shadow-[0_0_14px_3px_rgba(252,211,77,0.8)]",
  bad: "bg-rose-500 shadow-[0_0_14px_3px_rgba(244,63,94,0.8)]",
};

// A wall-mounted reader: 16x2 character display, three LEDs and a pad that accepts a dragged card.
export default function RfidReader({ phase, displayMessage, cameraIn, led = "idle", busy, hasSelection, onDropCard, onTapSelected, deviceLabel }) {
  const [over, setOver] = useState(false);
  const lines = lcdLines(phase, displayMessage, cameraIn);
  return (
    <div className="relative mx-auto w-full max-w-xl rounded-[24px] bg-gradient-to-b from-slate-800 to-slate-950 p-3 shadow-2xl ring-1 ring-black/40">
      <div className="flex items-center justify-between px-1 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-400">
        <span>Attendance terminal</span>
        <span className="truncate pl-3 normal-case tracking-normal text-slate-500" dir="ltr">{deviceLabel}</span>
      </div>
      <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
        <div className="rounded-xl bg-[#0b1d12] px-3 py-2 font-mono shadow-inner ring-2 ring-black/60" role="status" aria-label="Reader display">
          {lines.map((line, index) => (
            <p key={index} className="whitespace-pre text-[14px] leading-5 tracking-[0.12em] text-emerald-300 [text-shadow:0_0_8px_rgba(110,231,183,0.7)]" data-lcd-line={index + 1}>{line.replace(/ /g, " ")}</p>
          ))}
        </div>
        <div className="flex items-center justify-center gap-3 sm:flex-col" aria-hidden="true">
          <span className={`h-3.5 w-3.5 rounded-full transition ${led === "ok" ? LED.ok : LED.idle}`} />
          <span className={`h-3.5 w-3.5 rounded-full transition ${led === "wait" ? LED.wait : "bg-amber-300/25"}`} />
          <span className={`h-3.5 w-3.5 rounded-full transition ${led === "bad" ? LED.bad : "bg-rose-500/25"}`} />
        </div>
      </div>
      <div
        data-testid="reader-dropzone"
        onDragOver={(event) => { event.preventDefault(); event.dataTransfer.dropEffect = "copy"; setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setOver(false);
          const uid = event.dataTransfer.getData("text/plain");
          if (uid) onDropCard(uid);
        }}
        className={`relative mt-2 flex h-20 flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed transition ${over ? "border-emerald-300 bg-emerald-400/20" : "border-slate-600 bg-slate-900/70"}`}
      >
        {[0, 1, 2].map((ring) => (
          <span key={ring} className={`pointer-events-none absolute rounded-full border border-emerald-300/30 ${busy || over ? "animate-ping" : ""}`} style={{ width: 36 + ring * 26, height: 36 + ring * 26, animationDelay: `${ring * 200}ms` }} />
        ))}
        <svg viewBox="0 0 24 24" className="relative h-7 w-7 text-emerald-300" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
          <path d="M8 8a6 6 0 0 1 0 8M12 5a10 10 0 0 1 0 14M16 2a14 14 0 0 1 0 20" />
        </svg>
        <p className="relative mt-1 text-xs font-medium text-slate-300">{over ? "Release to scan" : "Drop a card here"}</p>
      </div>
      <div className="mt-2 flex items-center justify-between gap-3">
        <p className="text-[11px] text-slate-400">Drag a card onto the pad, or pick one and tap.</p>
        <button
          type="button"
          onClick={onTapSelected}
          disabled={!hasSelection || busy}
          className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-emerald-950 hover:bg-emerald-400 disabled:opacity-40"
        >
          {busy ? "Reading…" : "Tap selected card"}
        </button>
      </div>
    </div>
  );
}

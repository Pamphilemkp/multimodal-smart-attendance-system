"use client";

import { useState } from "react";
import { formatShortCode } from "../lib/codes.mjs";
import { initials } from "../lib/paging.mjs";

const codeStyle = { unicodeBidi: "isolate" };

export function ShortCode({ value }) {
  const text = formatShortCode(value);
  if (!text) return null;
  return (
    <span className="code-text" dir="ltr" style={codeStyle}>
      {text}
    </span>
  );
}

export function CodeName({ code, name }) {
  const short = formatShortCode(code);
  const title = name == null ? "" : String(name);
  if (!short) return title;
  if (!title) return <ShortCode value={short} />;
  return (
    <>
      <span className="code-text" dir="ltr" style={codeStyle}>
        {short}
      </span>
      {" · "}
      {title}
    </>
  );
}

export function LtrText({ children }) {
  if (children == null || children === "") return null;
  return (
    <span dir="ltr" style={codeStyle}>
      {children}
    </span>
  );
}

export function Banner({ kind = "error", children }) {
  const styles = {
    error: "border-rose-200 bg-rose-50 text-rose-900",
    success: "border-emerald-200 bg-emerald-50 text-emerald-950",
    info: "border-sky-200 bg-sky-50 text-sky-950",
  };
  if (!children) return null;
  return <div className={`rounded-xl border px-3 py-2 text-sm ${styles[kind] || styles.info}`}>{children}</div>;
}

export function Button({ children, tone = "primary", type = "button", ...props }) {
  const tones = {
    primary: "bg-teal-800 text-white shadow-sm hover:bg-teal-900",
    quiet: "bg-white text-slate-800 ring-1 ring-slate-300 hover:bg-slate-50",
    danger: "bg-rose-700 text-white hover:bg-rose-800",
  };
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center rounded-lg px-3 py-2 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:opacity-50 ${tones[tone]}`}
      {...props}
    >
      {children}
    </button>
  );
}

export function Field({ label, hint, children }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-slate-700">{label}</span>
      {children}
      {hint ? <span className="mt-1 block text-xs text-slate-500">{hint}</span> : null}
    </label>
  );
}

export function TextInput({ className = "", style, dir = "ltr", ...props }) {
  return (
    <input
      {...props}
      dir={dir}
      style={{ unicodeBidi: "isolate", ...style }}
      className={`w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none ring-teal-700 focus:ring-2 ${className}`}
    />
  );
}

export function SelectInput({ className = "", style, dir = "ltr", ...props }) {
  return (
    <select
      {...props}
      dir={dir}
      style={{ unicodeBidi: "isolate", ...style }}
      className={`w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none ring-teal-700 focus:ring-2 ${className}`}
    />
  );
}

export function Modal({ title, children, onClose }) {
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-slate-950/40 p-4 sm:items-center">
      <div className="max-h-[90vh] w-full max-w-lg overflow-auto rounded-2xl bg-white p-5 shadow-xl">
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
          <button type="button" onClick={onClose} className="text-sm text-slate-500">
            Close
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function Empty({ children }) {
  return <div className="rounded-xl border border-dashed border-slate-300 px-4 py-10 text-center text-sm text-slate-500">{children}</div>;
}

export function Panel({ title, action, children }) {
  return (
    <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4 shadow-sm sm:p-5">
      <div className="mb-3 flex items-center justify-between gap-3">
        {title ? <h2 className="text-base font-semibold text-slate-900">{title}</h2> : <span />}
        {action}
      </div>
      {children}
    </section>
  );
}

// Round avatar. Shows the stored profile photo when there is one, otherwise the initials.
export function Avatar({ studentId, name, size = 56, showPhoto = true, version = 0, square = false, className = "", fill = false }) {
  const [failedFor, setFailedFor] = useState(null);
  const failed = failedFor === `${studentId}:${version}`;
  const style = fill ? { fontSize: "inherit" } : { width: size, height: size, fontSize: Math.round(size / 2.6) };
  const shape = square ? "rounded-md" : "rounded-full";
  if (showPhoto && studentId && !failed) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={`/api/v1/students/${studentId}/face/photo?v=${version}`}
        alt={name ? `Photo of ${name}` : "Student photo"}
        style={style}
        className={`shrink-0 ${shape} object-cover ring-2 ring-white shadow ${className}`}
        onError={() => setFailedFor(`${studentId}:${version}`)}
      />
    );
  }
  return (
    <span style={style} className={`inline-flex shrink-0 items-center justify-center ${shape} bg-gradient-to-br from-slate-500 to-slate-700 font-semibold text-white ring-2 ring-white shadow ${className}`} aria-hidden="true">
      {initials(name)}
    </span>
  );
}

// Previous / Next with a count, used for every long list.
export function Pager({ page, pages, total, onPage, label = "items" }) {
  if (!total || pages <= 1) return total ? <p className="text-xs text-slate-500">{total} {label}</p> : null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 text-sm text-slate-600" data-testid="pager">
      <span>Page {page} of {pages} · {total} {label}</span>
      <span className="flex gap-2">
        <Button tone="quiet" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</Button>
        <Button tone="quiet" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</Button>
      </span>
    </div>
  );
}

const PILL_TONES = {
  ok: "bg-emerald-100 text-emerald-900 ring-emerald-200",
  warn: "bg-amber-100 text-amber-900 ring-amber-200",
  fail: "bg-rose-100 text-rose-900 ring-rose-200",
  info: "bg-sky-100 text-sky-900 ring-sky-200",
  unknown: "bg-slate-100 text-slate-700 ring-slate-200",
  physical: "bg-teal-100 text-teal-900 ring-teal-200",
  simulation: "bg-violet-100 text-violet-900 ring-violet-200",
  manual: "bg-orange-100 text-orange-900 ring-orange-200",
};

export function StatusPill({ tone = "unknown", children, className = "" }) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${PILL_TONES[tone] || PILL_TONES.unknown} ${className}`}>
      {children}
    </span>
  );
}

export function StatTile({ label, value, hint, tone = "slate" }) {
  const accent = { slate: "from-slate-50", teal: "from-teal-50", rose: "from-rose-50", emerald: "from-emerald-50", amber: "from-amber-50" }[tone] || "from-slate-50";
  return (
    <div className={`rounded-2xl border border-[#e6dfd2] bg-gradient-to-br ${accent} to-white px-4 py-3 shadow-sm`}>
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-3xl font-semibold tabular-nums text-slate-900">{value}</p>
      {hint ? <p className="mt-0.5 text-xs text-slate-500">{hint}</p> : null}
    </div>
  );
}

// Segmented control: options = [{value, label}]. Scrolls sideways on very narrow screens instead of wrapping badly.
export function Segmented({ value, onChange, options, label }) {
  return (
    <div role="tablist" aria-label={label} className="inline-flex max-w-full overflow-x-auto rounded-xl bg-slate-200/70 p-1">
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(option.value)}
            className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium transition ${active ? "bg-white font-semibold text-teal-900 shadow ring-1 ring-slate-300" : "text-slate-600 hover:text-slate-900"}`}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">{title}</h1>
        {subtitle ? <p className="mt-1 max-w-3xl text-sm text-slate-600">{subtitle}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

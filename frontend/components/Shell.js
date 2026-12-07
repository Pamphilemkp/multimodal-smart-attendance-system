"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "../lib/api";
import { useSession } from "./Session";

const LINKS = [
  ["/overview", "Overview"],
  ["/teaching", "My classes"],
  ["/students", "Students"],
  ["/academics", "Academics"],
  ["/rfid", "RFID cards"],
  ["/locations", "Locations"],
  ["/devices", "Devices"],
  ["/attendance", "Attendance"],
  ["/reports", "Reports"],
  ["/activity", "Activity"],
  ["/settings", "Settings"],
  ["/diagnostics", "System diagnostics"],
];

export default function Shell({ children }) {
  const user = useSession();
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const wide = pathname.startsWith("/dev/simulate");
  const visible = LINKS.filter(([href]) => user.role === "administrator" || (href !== "/academics" && href !== "/diagnostics" && href !== "/locations"));
  const links = [...visible, ["/dev/simulate", "Local testing"]];

  async function logout() {
    try {
      await api("/api/v1/auth/logout", { method: "POST" });
    } finally {
      router.replace("/login");
    }
  }

  const showNav = open;
  return (
    <div className="min-h-screen">
      {showNav && <button type="button" aria-label="Close navigation" className="fixed inset-0 z-30 bg-slate-950/40 backdrop-blur-[1px] lg:hidden" onClick={() => setOpen(false)} />}
      <aside
        aria-hidden={!showNav}
        className={`fixed inset-y-0 left-0 z-40 w-64 transform bg-[#102033] text-slate-100 shadow-2xl transition-transform duration-200 ease-out ${showNav ? "translate-x-0" : "-translate-x-full"}`}
      >
        <div className="flex items-start justify-between px-4 py-5">
          <div>
            <p className="text-xs uppercase tracking-[0.16em] text-teal-200">University attendance</p>
            <p className="mt-1 text-lg font-semibold leading-tight">Multimodal desk</p>
          </div>
          <button type="button" onClick={() => setOpen(false)} className="rounded-lg p-1.5 text-slate-300 hover:bg-white/10" aria-label="Hide navigation" tabIndex={showNav ? 0 : -1}>
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
          </button>
        </div>
        <nav className="flex max-h-[calc(100dvh-5.5rem)] flex-col gap-1 overflow-y-auto px-2 pb-6">
          {links.map(([href, label]) => {
            const active = pathname === href || pathname.startsWith(`${href}/`);
            return (
              <Link
                key={href}
                href={href}
                tabIndex={showNav ? 0 : -1}
                onClick={() => setOpen(false)}
                className={`rounded-lg px-3 py-2 text-sm ${active ? "bg-teal-700 text-white" : "text-slate-200 hover:bg-white/10"}`}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      </aside>
      <div className="min-w-0">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-[#e6dfd2] bg-[#f7f4ee]/95 px-3 py-2 backdrop-blur sm:px-4">
          <div className="flex min-w-0 items-center gap-3">
            <button type="button" className="rounded-lg border border-slate-300 bg-white p-2 text-slate-700 shadow-sm hover:bg-slate-50" onClick={() => setOpen((value) => !value)} aria-label={showNav ? "Hide navigation" : "Show navigation"} aria-expanded={showNav}>
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16" /></svg>
            </button>
            <div className="min-w-0 text-sm">
              <p className="truncate font-medium text-slate-900">{user.full_name}</p>
              <p className="truncate text-slate-500">{user.role}</p>
            </div>
          </div>
          <button type="button" onClick={logout} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm">
            Sign out
          </button>
        </header>
        <main className={wide ? "px-2 py-2 sm:px-3" : "mx-auto max-w-6xl px-3 py-4 sm:px-4 sm:py-6"}>{children}</main>
      </div>
    </div>
  );
}

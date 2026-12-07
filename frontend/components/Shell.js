"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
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
  const [collapsed, setCollapsed] = useState(false);
  const wide = pathname.startsWith("/dev/simulate");

  useEffect(() => {
    // Restore the choice after mount so server and browser render the same first frame.
    Promise.resolve().then(() => {
      try {
        if (window.localStorage.getItem("nav-collapsed") === "1") setCollapsed(true);
      } catch {
        /* storage can be blocked; the menu then simply starts open */
      }
    });
  }, []);

  function toggleNav() {
    if (window.matchMedia("(min-width: 768px)").matches) {
      setCollapsed((value) => {
        try { window.localStorage.setItem("nav-collapsed", value ? "0" : "1"); } catch { /* ignore */ }
        return !value;
      });
    } else {
      setOpen((value) => !value);
    }
  }
  const visible = LINKS.filter(([href]) => user.role === "administrator" || (href !== "/academics" && href !== "/diagnostics" && href !== "/locations"));
  const links = [...visible, ["/dev/simulate", "Local testing"]];

  async function logout() {
    try {
      await api("/api/v1/auth/logout", { method: "POST" });
    } finally {
      router.replace("/login");
    }
  }

  return (
    <div className={`min-h-screen md:grid ${collapsed ? "md:grid-cols-[0px_1fr]" : "md:grid-cols-[240px_1fr]"}`}>
      <aside className={`${open ? "block" : "hidden"} border-b border-slate-800 bg-[#102033] text-slate-100 ${collapsed ? "md:hidden" : "md:block"}`}>
        <div className="px-4 py-5">
          <p className="text-xs uppercase tracking-[0.16em] text-teal-200">University attendance</p>
          <p className="mt-1 text-lg font-semibold leading-tight">Multimodal desk</p>
        </div>
        <nav className="flex flex-col gap-1 px-2 pb-6">
          {links.map(([href, label]) => {
            const active = pathname === href || pathname.startsWith(`${href}/`);
            return (
              <Link
                key={href}
                href={href}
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
        <header className="flex items-center justify-between gap-3 border-b border-[#e6dfd2] bg-[#f7f4ee] px-4 py-3">
          <button type="button" className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-sm" onClick={toggleNav} aria-label={collapsed ? "Show navigation" : "Hide navigation"} aria-expanded={!collapsed}>
            <span aria-hidden="true">☰</span> <span className="hidden sm:inline">{collapsed ? "Show menu" : "Hide menu"}</span><span className="sm:hidden">Menu</span>
          </button>
          <div className="min-w-0 text-sm">
            <p className="truncate font-medium text-slate-900">{user.full_name}</p>
            <p className="truncate text-slate-500">{user.role}</p>
          </div>
          <button type="button" onClick={logout} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm">
            Sign out
          </button>
        </header>
        <main className={wide ? "px-3 py-3" : "mx-auto max-w-6xl px-4 py-6"}>{children}</main>
      </div>
    </div>
  );
}

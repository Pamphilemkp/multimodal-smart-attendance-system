"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "../lib/api";
import { useSession } from "./Session";

const ICONS = {
  overview: "M3 12l9-8 9 8M5 10v10h5v-6h4v6h5V10",
  classes: "M4 5h16v11H4zM8 20h8M12 16v4",
  attendance: "M5 4h14v16H5zM9 9h6M9 13h6M9 17h3",
  physical: "M7 7h10v10H7zM3 9h2M3 15h2M19 9h2M19 15h2M9 3v2M15 3v2M9 19v2M15 19v2",
  students: "M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0",
  cards: "M3 6h18v12H3zM3 10h18M7 15h4",
  academics: "M2 9l10-5 10 5-10 5zM6 11v5c0 1.5 3 3 6 3s6-1.5 6-3v-5",
  locations: "M12 21s7-6.2 7-11a7 7 0 10-14 0c0 4.8 7 11 7 11zM12 12a2 2 0 100-4 2 2 0 000 4z",
  devices: "M4 6h16v10H4zM9 20h6M12 16v4",
  settings: "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12l2-1-2-4-2 1-2-1-1-2h-4l-1 2-2 1-2-1-2 4 2 1v2l-2 1 2 4 2-1 2 1 1 2h4l1-2 2-1 2 1 2-4-2-1z",
  reports: "M5 20V10M12 20V4M19 20v-7",
  activity: "M3 12h4l3-8 4 16 3-8h4",
  diagnostics: "M12 3l9 16H3zM12 10v4M12 17h.01",
  testing: "M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3",
};

const GROUPS = [
  { title: "Daily", items: [["/overview", "Overview", "overview"], ["/teaching", "My classes", "classes"], ["/attendance", "Attendance", "attendance"], ["/physical", "Physical log", "physical"]] },
  { title: "People", items: [["/students", "Students", "students"], ["/rfid", "RFID cards", "cards"]] },
  { title: "Setup", items: [["/academics", "Academics", "academics"], ["/locations", "Locations", "locations"], ["/physical/setup", "Physical setup", "physical"], ["/devices", "Devices", "devices"], ["/settings", "Settings", "settings"]] },
  { title: "Insight", items: [["/reports", "Reports", "reports"], ["/activity", "Activity", "activity"], ["/diagnostics", "System diagnostics", "diagnostics"]] },
  { title: "Testing", items: [["/dev/simulate", "Local testing", "testing"]] },
];
const ADMIN_ONLY = new Set(["/academics", "/diagnostics", "/locations"]);

function Icon({ name }) {
  return (
    <svg viewBox="0 0 24 24" className="h-[18px] w-[18px] shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={ICONS[name]} />
    </svg>
  );
}

export default function Shell({ children }) {
  const user = useSession();
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false); // phone drawer
  const [collapsed, setCollapsed] = useState(false); // desktop sidebar
  const wide = pathname.startsWith("/dev/simulate");
  const groups = GROUPS.map((group) => ({
    ...group,
    items: group.items.filter(([href]) => user.role === "administrator" || !ADMIN_ONLY.has(href)),
  })).filter((group) => group.items.length > 0);

  async function logout() {
    try {
      await api("/api/v1/auth/logout", { method: "POST" });
    } finally {
      router.replace("/login");
    }
  }

  function toggle() {
    if (typeof window !== "undefined" && window.matchMedia("(min-width: 1024px)").matches) setCollapsed((value) => !value);
    else setOpen((value) => !value);
  }

  const hiddenOnDesktop = collapsed ? "lg:-translate-x-full" : "lg:translate-x-0";
  return (
    <div className="min-h-screen">
      {open && <button type="button" aria-label="Close navigation" className="fixed inset-0 z-30 bg-slate-950/50 backdrop-blur-[2px] lg:hidden" onClick={() => setOpen(false)} />}
      <aside
        aria-label="Main navigation"
        className={`fixed inset-y-0 left-0 z-40 w-64 transform bg-gradient-to-b from-[#0f2234] to-[#0b1a29] text-slate-100 shadow-2xl transition-transform duration-200 ease-out ${open ? "translate-x-0" : "-translate-x-full"} ${hiddenOnDesktop}`}
      >
        <div className="flex items-start justify-between px-4 py-5">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-600/90 text-white shadow">
              <Icon name="attendance" />
            </span>
            <div>
              <p className="whitespace-nowrap text-[10px] uppercase tracking-[0.12em] text-teal-200">University attendance</p>
              <p className="text-base font-semibold leading-tight">Multimodal desk</p>
            </div>
          </div>
          <button type="button" onClick={() => setOpen(false)} className="rounded-lg p-1.5 text-slate-300 hover:bg-white/10 lg:hidden" aria-label="Hide navigation">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
          </button>
        </div>
        <nav className="flex max-h-[calc(100dvh-5.5rem)] flex-col gap-4 overflow-y-auto px-3 pb-8">
          {groups.map((group) => (
            <div key={group.title}>
              <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-400">{group.title}</p>
              <div className="flex flex-col gap-0.5">
                {group.items.map(([href, label, icon]) => {
                  const active = pathname === href || (pathname.startsWith(`${href}/`) && !(href === "/physical" && pathname.startsWith("/physical/setup")));
                  return (
                    <Link
                      key={href}
                      href={href}
                      onClick={() => setOpen(false)}
                      aria-current={active ? "page" : undefined}
                      className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${active ? "bg-teal-600/90 text-white shadow-sm" : "text-slate-300 hover:bg-white/10 hover:text-white"}`}
                    >
                      <Icon name={icon} />
                      <span className="truncate">{label}</span>
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>
      </aside>
      <div className={`min-w-0 transition-[padding] duration-200 ${collapsed ? "lg:pl-0" : "lg:pl-64"}`}>
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-[#e6dfd2] bg-[#f7f4ee]/90 px-3 py-2 backdrop-blur sm:px-5">
          <div className="flex min-w-0 items-center gap-3">
            <button type="button" className="rounded-lg border border-slate-300 bg-white p-2 text-slate-700 shadow-sm hover:bg-slate-50" onClick={toggle} aria-label={open ? "Hide navigation" : "Show navigation"} aria-expanded={open}>
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16" /></svg>
            </button>
            <div className="min-w-0 text-sm leading-tight">
              <p className="truncate font-medium text-slate-900">{user.full_name}</p>
              <p className="truncate text-xs capitalize text-slate-500">{user.role}</p>
            </div>
          </div>
          <button type="button" onClick={logout} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm shadow-sm hover:bg-slate-50">
            Sign out
          </button>
        </header>
        <main className={wide ? "px-2 py-2 sm:px-3" : "mx-auto max-w-7xl px-3 py-5 sm:px-6 sm:py-7"}>{children}</main>
      </div>
    </div>
  );
}

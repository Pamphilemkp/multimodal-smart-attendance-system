"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { api } from "../lib/api";

export default function HomePage() {
  const router = useRouter();
  useEffect(() => {
    api("/api/v1/auth/me")
      .then(() => router.replace("/overview"))
      .catch(() => router.replace("/login"));
  }, [router]);
  return <main className="p-8 text-sm text-slate-600">Opening the desk…</main>;
}

"use client";

import Shell from "../../components/Shell";
import { SessionProvider } from "../../components/Session";

export default function DashboardLayout({ children }) {
  return (
    <SessionProvider>
      <Shell>{children}</Shell>
    </SessionProvider>
  );
}

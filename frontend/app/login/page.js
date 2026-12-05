"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "../../lib/api";
import { Banner, Button, Field, TextInput } from "../../components/ui";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setPending(true);
    try {
      await api("/api/v1/auth/login", { method: "POST", body: { email, password } });
      router.push("/overview");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign-in failed");
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <section className="hidden bg-[#102033] px-10 py-12 text-slate-100 lg:block">
        <p className="text-xs uppercase tracking-[0.18em] text-teal-200">Multimodal Smart Attendance</p>
        <h1 className="mt-4 max-w-md text-4xl font-semibold leading-tight">RFID finds the student. The camera checks that student.</h1>
        <p className="mt-4 max-w-md text-sm leading-6 text-slate-300">
          A card scan never searches every face in the university. Attendance is stored only when the card and that student&apos;s own template both succeed.
        </p>
      </section>
      <section className="flex items-center justify-center px-4 py-12">
        <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl border border-[#e6dfd2] bg-white p-6 shadow-sm">
          <div>
            <h1 className="text-2xl font-semibold text-slate-900">Staff sign-in</h1>
            <p className="mt-1 text-sm text-slate-500">Device nodes use an API key. They do not use this page.</p>
          </div>
          <Banner>{error}</Banner>
          <Field label="Email">
            <TextInput type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} required />
          </Field>
          <Field label="Password">
            <TextInput type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required />
          </Field>
          <Button type="submit" disabled={pending}>
            {pending ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      </section>
    </main>
  );
}

"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { AuthShell, FormError } from "@/components/auth-shell";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { Spinner } from "@/components/ui/primitives";
import { ApiError, api } from "@/lib/api";

export default function RegisterPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<{ message: string; dev_verify_url?: string } | null>(null);

  const plan = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("plan") : null;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (password !== confirm) {
      setError("The passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      const res = await api<{ message: string; dev_verify_url?: string }>("/api/auth/register", {
        method: "POST",
        body: { name: name.trim(), email: email.trim(), password },
        auth: false,
      });
      setDone(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create the account.");
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <AuthShell title="Account created" description="You can sign in now.">
        <div className="flex flex-col items-center gap-3 py-2 text-center">
          <p className="text-[13.5px] leading-relaxed text-muted">{done.message}</p>
          <Link href="/login" className="mt-2 w-full">
            <Button className="w-full">Go to sign in</Button>
          </Link>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="Create your LocalizeHub account"
      description={plan && plan !== "free" ? "Your workspace starts on the Free plan. Plan changes use the billing settings after sign-up." : "Free to start. No card needed."}
      footer={
        <>
          Already have an account?{" "}
          <Link href="/login" className="font-medium text-[#a78bfa] hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <FormError message={error} />
        <div>
          <Label htmlFor="name">Name</Label>
          <Input id="name" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name" autoComplete="name" />
        </div>
        <div>
          <Label htmlFor="email">Email</Label>
          <Input id="email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@studio.com" autoComplete="email" />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <Label htmlFor="password">Password</Label>
            <Input id="password" type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 8 characters" autoComplete="new-password" />
          </div>
          <div>
            <Label htmlFor="confirm">Confirm password</Label>
            <Input id="confirm" type="password" required minLength={8} value={confirm} onChange={(e) => setConfirm(e.target.value)} placeholder="Repeat password" autoComplete="new-password" />
          </div>
        </div>
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? <Spinner /> : null} Create account
        </Button>
        <p className="text-center text-[11.5px] leading-relaxed text-subtle">
          By creating an account you agree to use your own AI provider credentials for AI translation. Manual mode works without AI.
        </p>
      </form>
    </AuthShell>
  );
}

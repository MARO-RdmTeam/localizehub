"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { AuthShell, FormError, FormSuccess } from "@/components/auth-shell";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { Spinner } from "@/components/ui/primitives";
import { ApiError, api } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [devUrl, setDevUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setInfo(null);
    setDevUrl(null);
    try {
      const res = await api<{ message: string; dev_reset_url?: string }>("/api/auth/forgot-password", {
        method: "POST",
        body: { email: email.trim() },
        auth: false,
      });
      setInfo(res.message);
      if (res.dev_reset_url) setDevUrl(res.dev_reset_url);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not send the reset email.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Reset your password"
      description="Enter your email and we will send a reset link."
      footer={<Link href="/login" className="font-medium text-[#a78bfa] hover:underline">Back to sign in</Link>}
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <FormError message={error} />
        <FormSuccess message={info} />
        {devUrl && (
          <div className="rounded-lg border border-accent/30 bg-accent-soft px-3 py-2.5 text-[12.5px] leading-relaxed text-accent">
            Email delivery is not configured on this server (development mode).{" "}
            <a href={devUrl} className="font-medium underline">Open the reset link</a>.
          </div>
        )}
        <div>
          <Label htmlFor="email">Email</Label>
          <Input id="email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@studio.com" autoComplete="email" />
        </div>
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? <Spinner /> : null} Send reset link
        </Button>
      </form>
    </AuthShell>
  );
}

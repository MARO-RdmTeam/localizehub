"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { AuthShell, FormError, FormSuccess } from "@/components/auth-shell";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { Spinner } from "@/components/ui/primitives";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const { login, refresh } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [needsVerify, setNeedsVerify] = useState(false);
  const [info, setInfo] = useState<string | null>(null);
  const [devVerifyUrl, setDevVerifyUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function nextPath(): string {
    if (typeof window === "undefined") return "/dashboard";
    const next = new URLSearchParams(window.location.search).get("next");
    if (next && next.startsWith("/") && !next.startsWith("//")) return next;
    return "/dashboard";
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setBusy(true);
    try {
      await login(email.trim(), password);
      const next = nextPath();
      if (next !== "/dashboard") await refresh();
      router.push(next);
    } catch (err) {
      if (err instanceof ApiError && err.code === "email_not_verified") {
        setNeedsVerify(true);
        setError("Verify your email address before you sign in.");
      } else {
        setError(err instanceof ApiError ? err.message : "Could not sign in.");
      }
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    setError(null);
    setInfo(null);
    try {
      const res = await api<{ message: string; dev_verify_url?: string }>("/api/auth/resend-verification", {
        method: "POST",
        body: { email: email.trim() },
        auth: false,
      });
      setInfo(res.message);
      if (res.dev_verify_url) setDevVerifyUrl(res.dev_verify_url);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not resend the email.");
    }
  }

  return (
    <AuthShell
      title="Sign in to LocalizeHub"
      description="Continue localizing your games."
      footer={
        <>
          New to LocalizeHub?{" "}
          <Link href="/register" className="font-medium text-[#a78bfa] hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <FormError message={error} />
        <FormSuccess message={info} />
        {devVerifyUrl && (
          <div className="rounded-lg border border-accent/30 bg-accent-soft px-3 py-2.5 text-[12.5px] leading-relaxed text-accent">
            Email delivery is not configured on this server (development mode).{" "}
            <a href={devVerifyUrl} className="font-medium underline">
              Verify your email now
            </a>
            .
          </div>
        )}
        <div>
          <Label htmlFor="email">Email</Label>
          <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@studio.com" />
        </div>
        <div>
          <div className="flex items-center justify-between">
            <Label htmlFor="password">Password</Label>
            <Link href="/forgot-password" className="mb-1.5 text-xs text-[#a78bfa] hover:underline">
              Forgot password?
            </Link>
          </div>
          <Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" />
        </div>
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? <Spinner /> : null} Sign in
        </Button>
        {needsVerify && (
          <button type="button" onClick={resend} className="w-full text-center text-[13px] text-[#a78bfa] hover:underline">
            Resend verification email
          </button>
        )}
      </form>
    </AuthShell>
  );
}

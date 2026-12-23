"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AuthShell, FormError, FormSuccess } from "@/components/auth-shell";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { Spinner } from "@/components/ui/primitives";
import { ApiError, api } from "@/lib/api";

function VerifyContent() {
  const params = useSearchParams();
  const token = params.get("token");
  const [state, setState] = useState<"working" | "ok" | "error">("working");
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState("");
  const [info, setInfo] = useState<string | null>(null);
  const [devUrl, setDevUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setState("error");
      setMessage("This page needs a verification token. Open the link from your email.");
      return;
    }
    api<{ message: string }>("/api/auth/verify-email", { method: "POST", body: { token }, auth: false })
      .then((res) => {
        setState("ok");
        setMessage(res.message);
      })
      .catch((err) => {
        setState("error");
        setMessage(err instanceof ApiError ? err.message : "Verification failed.");
      });
  }, [token]);

  async function resend(e: React.FormEvent) {
    e.preventDefault();
    setInfo(null);
    setDevUrl(null);
    try {
      const res = await api<{ message: string; dev_verify_url?: string }>("/api/auth/resend-verification", {
        method: "POST",
        body: { email: email.trim() },
        auth: false,
      });
      setInfo(res.message);
      if (res.dev_verify_url) setDevUrl(res.dev_verify_url);
    } catch (err) {
      setInfo(err instanceof ApiError ? err.message : "Could not resend the email.");
    }
  }

  return (
    <AuthShell title="Email verification">
      {state === "working" && (
        <div className="flex items-center gap-2.5 py-2 text-[13.5px] text-muted">
          <Spinner /> Verifying your email address…
        </div>
      )}
      {state === "ok" && (
        <div className="space-y-4">
          <FormSuccess message={message} />
          <Link href="/login"><Button className="w-full">Sign in</Button></Link>
        </div>
      )}
      {state === "error" && (
        <div className="space-y-4">
          <FormError message={message} />
          <form onSubmit={resend} className="space-y-3">
            <div>
              <Label htmlFor="resend-email">Send a new verification link</Label>
              <Input id="resend-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@studio.com" />
            </div>
            <Button type="submit" variant="secondary" className="w-full">Resend verification email</Button>
          </form>
          <FormSuccess message={info} />
          {devUrl && (
            <div className="rounded-lg border border-accent/30 bg-accent-soft px-3 py-2.5 text-[12.5px] text-accent">
              Development mode: <a href={devUrl} className="font-medium underline">verify now</a>
            </div>
          )}
          <Link href="/login" className="block text-center text-[13px] text-[#a78bfa] hover:underline">Back to sign in</Link>
        </div>
      )}
    </AuthShell>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center"><Spinner /></div>}>
      <VerifyContent />
    </Suspense>
  );
}

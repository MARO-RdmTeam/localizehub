"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Users } from "lucide-react";
import { AuthShell, FormError, FormSuccess } from "@/components/auth-shell";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/primitives";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

function InviteContent() {
  const params = useSearchParams();
  const router = useRouter();
  const { user, loading, refresh } = useAuth();
  const token = params.get("token") || "";
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function accept() {
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ message: string; workspace_id: string; role: string }>("/api/workspaces/invites/accept", {
        method: "POST",
        body: { token },
      });
      setInfo(res.message);
      await refresh();
      setTimeout(() => router.push("/dashboard"), 600);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not accept the invite.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <AuthShell title="Workspace invite">
        <div className="flex items-center gap-2 text-sm text-muted"><Spinner /> Loading…</div>
      </AuthShell>
    );
  }

  return (
    <AuthShell title="Workspace invite" description="Join your team's LocalizeHub workspace.">
      {!token ? (
        <FormError message="This invite link has no token." />
      ) : !user ? (
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-border bg-surface p-3.5 text-[13px] leading-relaxed text-muted">
            <Users className="mt-0.5 size-4 shrink-0 text-primary" />
            <span>Sign in or create an account with the email address that received the invite, then open this link again.</span>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            <Link href={`/login?next=${encodeURIComponent(`/invite?token=${token}`)}`}><Button className="w-full">Sign in</Button></Link>
            <Link href="/register"><Button variant="secondary" className="w-full">Create account</Button></Link>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <p className="text-[13px] leading-relaxed text-muted">
            You are signed in as <span className="font-medium text-foreground">{user.email}</span>. Accept the invite to join the shared workspace.
          </p>
          <FormError message={error} />
          <FormSuccess message={info} />
          <Button className="w-full" onClick={accept} disabled={busy}>
            {busy ? <Spinner /> : null} Accept invite
          </Button>
        </div>
      )}
    </AuthShell>
  );
}

export default function InvitePage() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center"><Spinner /></div>}>
      <InviteContent />
    </Suspense>
  );
}

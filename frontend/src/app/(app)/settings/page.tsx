"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, CreditCard, KeyRound, Save, UserRound } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { Badge, PageHeader, Progress, Spinner } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { ApiError, api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { PlanLimits, PublicPlan } from "@/lib/types";
import { formatNumber } from "@/lib/utils";

export default function SettingsPage() {
  const { user, workspace, refresh, setWorkspace } = useAuth();
  const { toast } = useToast();

  const [name, setName] = useState(user?.name ?? "");
  const [savingProfile, setSavingProfile] = useState(false);

  const [currentPw, setCurrentPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confirmPw, setConfirmPw] = useState("");
  const [savingPw, setSavingPw] = useState(false);

  const [plans, setPlans] = useState<PublicPlan[]>([]);
  const [checkoutBusy, setCheckoutBusy] = useState<string | null>(null);
  const [billingMessage, setBillingMessage] = useState<string | null>(null);

  useEffect(() => {
    if (user) setName(user.name);
  }, [user]);

  useEffect(() => {
    api<PublicPlan[]>("/api/public/plans", { auth: false })
      .then((d) => Array.isArray(d) && setPlans(d))
      .catch(() => undefined);
  }, []);

  const reloadWorkspace = useCallback(async () => {
    try {
      const me = await api<{ workspace: NonNullable<typeof workspace> }>("/api/auth/me");
      setWorkspace(me.workspace);
    } catch {
      /* ignore */
    }
  }, [setWorkspace]);

  async function saveProfile() {
    if (!name.trim()) return;
    setSavingProfile(true);
    try {
      await api("/api/auth/me", { method: "PATCH", body: { name: name.trim() } });
      await refresh();
      toast({ title: "Profile saved", variant: "success" });
    } catch (err) {
      toast({ title: "Could not save the profile", description: errorMessage(err), variant: "error" });
    } finally {
      setSavingProfile(false);
    }
  }

  async function changePassword() {
    setBillingMessage(null);
    if (newPw.length < 8) {
      toast({ title: "Password must be at least 8 characters", variant: "error" });
      return;
    }
    if (newPw !== confirmPw) {
      toast({ title: "The new passwords do not match", variant: "error" });
      return;
    }
    setSavingPw(true);
    try {
      await api("/api/auth/change-password", { method: "POST", body: { current_password: currentPw, new_password: newPw } });
      toast({ title: "Password changed", description: "Use the new password the next time you sign in.", variant: "success" });
      setCurrentPw("");
      setNewPw("");
      setConfirmPw("");
    } catch (err) {
      toast({ title: "Could not change the password", description: errorMessage(err), variant: "error" });
    } finally {
      setSavingPw(false);
    }
  }

  async function startCheckout(planKey: string) {
    setCheckoutBusy(planKey);
    setBillingMessage(null);
    try {
      const res = await api<{ url: string }>("/api/billing/checkout", { method: "POST", body: { plan: planKey } });
      window.location.href = res.url;
    } catch (err) {
      const message = err instanceof ApiError ? err.message : errorMessage(err);
      setBillingMessage(message);
      toast({ title: "Billing is not available", description: message, variant: "error" });
    } finally {
      setCheckoutBusy(null);
    }
  }

  if (!user || !workspace) return null;
  const limits = workspace.limits;
  const canManage = workspace.role === "owner" || workspace.role === "admin";
  const used = workspace.usage;
  const aiPct = used.ai_chars_limit ? Math.min(100, (used.ai_chars_used / used.ai_chars_limit) * 100) : 0;
  const otherPlans = plans.filter((p) => p.key !== workspace.plan);

  const limitRows: { label: string; value: string }[] = [
    { label: "Projects", value: String(limits.max_projects ?? "∞") },
    { label: "Strings per project", value: formatNumber(limits.max_strings_per_project ?? 0) },
    { label: "Target languages per project", value: String(limits.max_languages ?? 0) },
    { label: "AI characters per month", value: formatNumber(limits.ai_chars_per_month ?? 0) },
    { label: "File formats", value: (limits.formats ?? []).map((f) => f.toUpperCase()).join(", ") || "—" },
    { label: "Glossary", value: limits.glossary ? "Included" : "Not included" },
    { label: "ZIP export", value: limits.zip_export ? "Included" : "Not included" },
    { label: "Team members", value: limits.team ? `Up to ${limits.max_members ?? 1}` : "Single user" },
  ];

  return (
    <div>
      <PageHeader title="Account settings" description="Your profile, password, plan and usage." />

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><UserRound className="size-4 text-primary" /> Profile</CardTitle>
            <CardDescription>Your name is shown in the activity log and to workspace members.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <Label htmlFor="profile-email">Email</Label>
              <Input id="profile-email" value={user.email} disabled />
              <p className="mt-1 text-[11px] text-subtle">Email addresses cannot be changed in this version.</p>
            </div>
            <div>
              <Label htmlFor="profile-name">Name</Label>
              <Input id="profile-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} />
            </div>
            <div className="flex justify-end">
              <Button onClick={saveProfile} disabled={savingProfile || !name.trim() || name.trim() === user.name}>
                {savingProfile ? <Spinner /> : <Save className="size-4" />} Save profile
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><KeyRound className="size-4 text-primary" /> Change password</CardTitle>
            <CardDescription>Use at least 8 characters.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <Label htmlFor="pw-current">Current password</Label>
              <Input id="pw-current" type="password" autoComplete="current-password" value={currentPw} onChange={(e) => setCurrentPw(e.target.value)} />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <Label htmlFor="pw-new">New password</Label>
                <Input id="pw-new" type="password" autoComplete="new-password" value={newPw} onChange={(e) => setNewPw(e.target.value)} />
              </div>
              <div>
                <Label htmlFor="pw-confirm">Confirm new password</Label>
                <Input id="pw-confirm" type="password" autoComplete="new-password" value={confirmPw} onChange={(e) => setConfirmPw(e.target.value)} />
              </div>
            </div>
            <div className="flex justify-end">
              <Button onClick={changePassword} disabled={savingPw || !currentPw || !newPw || !confirmPw}>
                {savingPw ? <Spinner /> : <KeyRound className="size-4" />} Update password
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card className="mt-5">
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2"><CreditCard className="size-4 text-primary" /> Plan and usage</CardTitle>
            <CardDescription>Limits come from the server configuration. Plan changes use the billing provider configured on the server.</CardDescription>
          </div>
          <Badge variant="primary">{workspace.plan_name} plan</Badge>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-lg border border-border bg-surface p-4">
              <div className="flex items-center justify-between text-xs">
                <span className="text-muted">AI characters this month</span>
                <span className="text-foreground">{formatNumber(used.ai_chars_used)} / {formatNumber(used.ai_chars_limit)}</span>
              </div>
              <Progress value={aiPct} tone="accent" className="mt-2.5" />
              <p className="mt-2 text-[11px] text-subtle">Counted only for successful AI drafts and suggestions. Resets on the first day of each month (UTC).</p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4">
              <div className="flex items-center justify-between text-xs">
                <span className="text-muted">Projects</span>
                <span className="text-foreground">{used.projects ?? 0} / {limits.max_projects ?? "∞"}</span>
              </div>
              <Progress value={limits.max_projects ? Math.min(100, ((used.projects ?? 0) / limits.max_projects) * 100) : 0} className="mt-2.5" />
              <p className="mt-2 text-[11px] text-subtle">To raise a limit, change the plan or update the server plan configuration.</p>
            </div>
          </div>

          <div className="grid gap-x-8 gap-y-2 rounded-lg border border-border bg-surface p-4 text-[13px] sm:grid-cols-2">
            {limitRows.map((row) => (
              <div key={row.label} className="flex items-start justify-between gap-3 border-b border-border/50 py-1.5 last:border-0 sm:border-0">
                <span className="text-muted">{row.label}</span>
                <span className="text-right text-foreground">{row.value}</span>
              </div>
            ))}
          </div>

          {plans.length > 0 && (
            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-subtle">Other plans</p>
              <div className="grid gap-3 sm:grid-cols-2">
                {otherPlans.map((p) => (
                  <div key={p.key} className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-4">
                    <div className="flex items-center justify-between">
                      <span className="text-[14px] font-semibold">{p.name}</span>
                      <span className="text-[13px] text-muted">${p.price}/month</span>
                    </div>
                    <ul className="space-y-1 text-xs text-muted">
                      <li className="flex gap-1.5"><Check className="mt-0.5 size-3 text-primary" /> {p.max_projects} projects, {formatNumber(p.max_strings_per_project)} strings each</li>
                      <li className="flex gap-1.5"><Check className="mt-0.5 size-3 text-primary" /> {formatNumber(p.ai_chars_per_month)} AI characters / month</li>
                      <li className="flex gap-1.5"><Check className="mt-0.5 size-3 text-primary" /> {p.formats.length} formats, {p.max_languages} target languages</li>
                      {p.glossary && <li className="flex gap-1.5"><Check className="mt-0.5 size-3 text-primary" /> Glossary and locked terminology</li>}
                      {p.zip_export && <li className="flex gap-1.5"><Check className="mt-0.5 size-3 text-primary" /> ZIP export</li>}
                      {p.team && <li className="flex gap-1.5"><Check className="mt-0.5 size-3 text-primary" /> Team collaboration ({p.max_members} seats)</li>}
                    </ul>
                    <Button
                      variant="secondary"
                      size="sm"
                      className="mt-1 w-full"
                      disabled={!canManage || checkoutBusy === p.key}
                      onClick={() => startCheckout(p.key)}
                    >
                      {checkoutBusy === p.key ? <Spinner /> : null} {canManage ? `Upgrade to ${p.name}` : "Only admins can change the plan"}
                    </Button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {billingMessage && (
            <div className="rounded-lg border border-warning/30 bg-warning/10 px-3.5 py-3 text-[13px] leading-relaxed text-warning">
              {billingMessage}
            </div>
          )}
          <p className="text-xs leading-relaxed text-subtle">
            This deployment does not process card payments by itself. When the server has Stripe keys configured (<code className="rounded bg-elevated px-1 font-mono">STRIPE_SECRET_KEY</code>, price IDs), the upgrade button opens Stripe Checkout. Without them, the server returns a clear “billing not configured” message — no fake payment flow.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}

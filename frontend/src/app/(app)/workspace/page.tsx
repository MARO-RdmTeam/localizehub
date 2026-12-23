"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Bot,
  Check,
  KeyRound,
  Pencil,
  Plus,
  Save,
  Send,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { Badge, EmptyState, PageHeader, Spinner, Switch } from "@/components/ui/primitives";
import { Table, TableWrap, Td, Th } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ActivityItem, AIProvider, Invite, Member, WorkspaceSummary } from "@/lib/types";
import { formatDateTime, timeAgo } from "@/lib/utils";

type WorkspaceDetail = WorkspaceSummary & {
  members: Member[];
  usage: WorkspaceSummary["usage"] & { members: number; max_members: number };
};

type ProviderForm = {
  name: string;
  provider_type: "openai_compatible" | "libretranslate" | "google_cloud";
  base_url: string;
  model: string;
  api_key: string;
  is_default: boolean;
};

const EMPTY_PROVIDER: ProviderForm = {
  name: "",
  provider_type: "openai_compatible",
  base_url: "",
  model: "gpt-4o-mini",
  api_key: "",
  is_default: false,
};

const PROVIDER_HINTS: Record<string, { base_url: string; model: string; key: string }> = {
  openai_compatible: {
    base_url: "https://api.openai.com/v1 (or http://localhost:11434/v1 for Ollama)",
    model: "gpt-4o-mini, llama3.1, qwen2.5 …",
    key: "Required for OpenAI. Not needed for local models.",
  },
  libretranslate: {
    base_url: "https://libretranslate.com or your self-hosted URL",
    model: "Not used by LibreTranslate",
    key: "Optional (depends on your LibreTranslate server)",
  },
  google_cloud: {
    base_url: "Leave empty for https://translation.googleapis.com",
    model: "Not used by Google Cloud Translation",
    key: "Required: Google Cloud Translation API key",
  },
};

export default function WorkspacePage() {
  const { workspace, refresh, setWorkspace } = useAuth();
  const { toast } = useToast();

  const [detail, setDetail] = useState<WorkspaceDetail | null>(null);
  const [invites, setInvites] = useState<Invite[]>([]);
  const [providers, setProviders] = useState<AIProvider[]>([]);
  const [activity, setActivity] = useState<ActivityItem[]>([]);
  const [wsName, setWsName] = useState("");
  const [savingName, setSavingName] = useState(false);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("translator");
  const [inviting, setInviting] = useState(false);
  const [lastInviteLink, setLastInviteLink] = useState<string | null>(null);

  const [providerDialog, setProviderDialog] = useState<{ mode: "add" } | { mode: "edit"; provider: AIProvider } | null>(null);
  const [providerForm, setProviderForm] = useState<ProviderForm>(EMPTY_PROVIDER);
  const [providerBusy, setProviderBusy] = useState(false);
  const [deleteProvider, setDeleteProvider] = useState<AIProvider | null>(null);
  const [removeMember, setRemoveMember] = useState<Member | null>(null);
  const [busyAction, setBusyAction] = useState(false);

  const canManage = workspace?.role === "owner" || workspace?.role === "admin";
  const isOwner = workspace?.role === "owner";
  const teamEnabled = workspace?.limits.team ?? false;

  const loadAll = useCallback(async () => {
    try {
      const [d, inv, prov, act] = await Promise.all([
        api<WorkspaceDetail>("/api/workspaces/current"),
        canManage ? api<Invite[]>("/api/workspaces/invites").catch(() => []) : Promise.resolve([] as Invite[]),
        api<AIProvider[]>("/api/workspaces/ai-providers"),
        api<ActivityItem[]>("/api/workspaces/activity?limit=40"),
      ]);
      setDetail(d);
      setWsName(d.name);
      setInvites(inv);
      setProviders(prov);
      setActivity(act);
    } catch (err) {
      toast({ title: "Could not load the workspace", description: errorMessage(err), variant: "error" });
    }
  }, [canManage, toast]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function saveName() {
    setSavingName(true);
    try {
      await api("/api/workspaces/current", { method: "PATCH", body: { name: wsName.trim() } });
      toast({ title: "Workspace name saved", variant: "success" });
      await refresh();
      await loadAll();
    } catch (err) {
      toast({ title: "Could not rename", description: errorMessage(err), variant: "error" });
    } finally {
      setSavingName(false);
    }
  }

  async function sendInvite() {
    if (!inviteEmail.trim()) return;
    setInviting(true);
    setLastInviteLink(null);
    try {
      const res = await api<Invite & { message: string; dev_invite_url?: string }>("/api/workspaces/invites", {
        method: "POST",
        body: { email: inviteEmail.trim(), role: inviteRole },
      });
      toast({ title: "Invite created", description: `Invite sent to ${res.email}.`, variant: "success" });
      setInviteEmail("");
      if (res.dev_invite_url) setLastInviteLink(res.dev_invite_url);
      await loadAll();
    } catch (err) {
      toast({ title: "Could not invite", description: errorMessage(err), variant: "error" });
    } finally {
      setInviting(false);
    }
  }

  async function cancelInvite(inv: Invite) {
    try {
      await api(`/api/workspaces/invites/${inv.id}`, { method: "DELETE" });
      toast({ title: "Invite cancelled", variant: "success" });
      await loadAll();
    } catch (err) {
      toast({ title: "Could not cancel the invite", description: errorMessage(err), variant: "error" });
    }
  }

  async function changeRole(member: Member, role: string) {
    try {
      await api(`/api/workspaces/members/${member.user_id}`, { method: "PATCH", body: { role } });
      toast({ title: `${member.name} is now ${role}`, variant: "success" });
      await loadAll();
    } catch (err) {
      toast({ title: "Could not change the role", description: errorMessage(err), variant: "error" });
    }
  }

  async function confirmRemoveMember() {
    if (!removeMember) return;
    setBusyAction(true);
    try {
      await api(`/api/workspaces/members/${removeMember.user_id}`, { method: "DELETE" });
      toast({ title: "Member removed", description: removeMember.email, variant: "success" });
      setRemoveMember(null);
      await loadAll();
    } catch (err) {
      toast({ title: "Could not remove the member", description: errorMessage(err), variant: "error" });
    } finally {
      setBusyAction(false);
    }
  }

  function openAddProvider() {
    setProviderForm(EMPTY_PROVIDER);
    setProviderDialog({ mode: "add" });
  }

  function openEditProvider(p: AIProvider) {
    setProviderForm({
      name: p.name,
      provider_type: p.provider_type as ProviderForm["provider_type"],
      base_url: p.base_url,
      model: p.model,
      api_key: "",
      is_default: p.is_default,
    });
    setProviderDialog({ mode: "edit", provider: p });
  }

  async function saveProvider() {
    if (!providerForm.name.trim()) {
      toast({ title: "Give the provider a name", variant: "error" });
      return;
    }
    setProviderBusy(true);
    try {
      const body: Record<string, unknown> = {
        name: providerForm.name.trim(),
        provider_type: providerForm.provider_type,
        base_url: providerForm.base_url.trim(),
        model: providerForm.model.trim(),
        is_default: providerForm.is_default,
      };
      if (providerForm.api_key.trim()) body.api_key = providerForm.api_key.trim();
      if (providerDialog?.mode === "edit") {
        await api(`/api/workspaces/ai-providers/${providerDialog.provider.id}`, { method: "PATCH", body });
        toast({ title: "AI provider updated", variant: "success" });
      } else {
        await api("/api/workspaces/ai-providers", { method: "POST", body });
        toast({ title: "AI provider added", variant: "success" });
      }
      setProviderDialog(null);
      await loadAll();
    } catch (err) {
      toast({ title: "Could not save the provider", description: errorMessage(err), variant: "error" });
    } finally {
      setProviderBusy(false);
    }
  }

  async function confirmDeleteProvider() {
    if (!deleteProvider) return;
    setBusyAction(true);
    try {
      await api(`/api/workspaces/ai-providers/${deleteProvider.id}`, { method: "DELETE" });
      toast({ title: "AI provider deleted", variant: "success" });
      setDeleteProvider(null);
      await loadAll();
    } catch (err) {
      toast({ title: "Could not delete the provider", description: errorMessage(err), variant: "error" });
    } finally {
      setBusyAction(false);
    }
  }

  async function makeDefault(p: AIProvider) {
    try {
      await api(`/api/workspaces/ai-providers/${p.id}`, { method: "PATCH", body: { is_default: true } });
      toast({ title: `${p.name} is now the default provider`, variant: "success" });
      await loadAll();
    } catch (err) {
      toast({ title: "Could not update the provider", description: errorMessage(err), variant: "error" });
    }
  }

  if (!detail) {
    return <div className="flex items-center gap-2 py-14 text-sm text-muted"><Spinner /> Loading workspace…</div>;
  }

  const hint = PROVIDER_HINTS[providerForm.provider_type];
  const assignableMembers = detail.members.filter((m) => m.role !== "owner");
  const overPlan = activity.length === 0;

  return (
    <div>
      <PageHeader
        title="Workspace"
        description="Manage your team, AI providers and the shared activity log."
        actions={<Badge variant="primary">{detail.plan_name} plan</Badge>}
      />

      <div className="space-y-5">
        {/* Workspace name */}
        <Card>
          <CardHeader>
            <CardTitle>Workspace name</CardTitle>
            <CardDescription>Members see this name in the sidebar. {canManage ? "" : "Only owners and admins can change it."}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 sm:flex-row">
            <Input value={wsName} onChange={(e) => setWsName(e.target.value)} disabled={!canManage} maxLength={160} className="sm:max-w-sm" />
            <Button onClick={saveName} disabled={!canManage || savingName || !wsName.trim()}>
              {savingName ? <Spinner /> : <Save className="size-4" />} Save name
            </Button>
          </CardContent>
        </Card>

        {/* Members */}
        <Card>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Members</CardTitle>
              <CardDescription>
                {detail.members.length} member(s) · {detail.plan_name} plan allows {detail.limits.max_members ?? 1} seat(s). Roles: Owner, Admin, Translator, Reviewer.
              </CardDescription>
            </div>
            {!teamEnabled && <Badge variant="warning">Team is a Studio feature</Badge>}
          </CardHeader>
          <CardContent className="space-y-4">
            <TableWrap>
              <Table>
                <thead>
                  <tr>
                    <Th>Member</Th>
                    <Th>Email</Th>
                    <Th>Role</Th>
                    <Th>Joined</Th>
                    <Th className="text-right">Actions</Th>
                  </tr>
                </thead>
                <tbody>
                  {detail.members.map((m) => (
                    <tr key={m.user_id} className="hover:bg-elevated/40">
                      <Td>
                        <span className="font-medium">{m.name}</span>
                        {m.is_you && <Badge variant="outline" className="ml-2">you</Badge>}
                      </Td>
                      <Td className="text-muted">{m.email}</Td>
                      <Td>
                        {m.role === "owner" ? (
                          <Badge variant="primary">Owner</Badge>
                        ) : canManage ? (
                          <Select
                            value={m.role}
                            onChange={(e) => changeRole(m, e.target.value)}
                            className="h-8 w-32 text-xs"
                            aria-label={`Role of ${m.email}`}
                          >
                            <option value="translator">Translator</option>
                            <option value="reviewer">Reviewer</option>
                            {(isOwner || m.role === "admin") && <option value="admin">Admin</option>}
                          </Select>
                        ) : (
                          <Badge variant="default" className="capitalize">{m.role}</Badge>
                        )}
                      </Td>
                      <Td className="text-xs text-muted">{formatDateTime(m.joined_at)}</Td>
                      <Td className="text-right">
                        {m.role !== "owner" && m.user_id !== detail.members.find((x) => x.is_you)?.user_id && canManage && (isOwner || m.role !== "admin") ? (
                          <button onClick={() => setRemoveMember(m)} className="rounded-md p-1.5 text-muted hover:bg-danger-soft hover:text-danger" aria-label={`Remove ${m.email}`}>
                            <Trash2 className="size-4" />
                          </button>
                        ) : (
                          <span className="text-xs text-subtle">—</span>
                        )}
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </TableWrap>

            <div className="rounded-lg border border-border bg-surface p-4">
              <p className="flex items-center gap-1.5 text-[13px] font-medium"><UserPlus className="size-4 text-primary" /> Invite a member</p>
              {!canManage ? (
                <p className="mt-2 text-xs text-muted">Only owners and admins can invite members.</p>
              ) : !teamEnabled ? (
                <p className="mt-2 text-xs leading-relaxed text-muted">
                  Team collaboration is available on the Studio plan. <a href="/settings" className="text-[#a78bfa] hover:underline">See plans in Settings</a>.
                </p>
              ) : (
                <>
                  <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                    <Input type="email" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} placeholder="translator@studio.com" className="sm:max-w-xs" />
                    <Select value={inviteRole} onChange={(e) => setInviteRole(e.target.value)} className="sm:w-40">
                      <option value="translator">Translator</option>
                      <option value="reviewer">Reviewer</option>
                      {isOwner && <option value="admin">Admin</option>}
                    </Select>
                    <Button onClick={sendInvite} disabled={inviting || !inviteEmail.trim()}>
                      {inviting ? <Spinner /> : <Send className="size-4" />} Send invite
                    </Button>
                  </div>
                  <p className="mt-2 text-[11.5px] leading-relaxed text-subtle">
                    Translators edit translations and upload files. Reviewers also approve translations. Admins manage projects, members and settings.
                  </p>
                  {lastInviteLink && (
                    <div className="mt-2 rounded-md border border-accent/30 bg-accent-soft px-3 py-2 text-[12px] leading-relaxed text-accent">
                      Email delivery is not configured (development mode). Share this invite link with the member:{" "}
                      <a href={lastInviteLink} className="font-medium underline break-all">{lastInviteLink}</a>
                    </div>
                  )}
                  {invites.length > 0 && (
                    <div className="mt-4 space-y-1.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-subtle">Pending invites</p>
                      {invites.map((inv) => (
                        <div key={inv.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-card px-3 py-2 text-[12.5px]">
                          <span className="text-foreground">{inv.email}</span>
                          <span className="flex items-center gap-2 text-xs text-muted">
                            <Badge variant="outline">{inv.role}</Badge>
                            <span className={inv.expired ? "text-danger" : "text-subtle"}>{inv.expired ? "expired" : `expires ${timeAgo(inv.expires_at).replace(" ago", "")}`}</span>
                            <button onClick={() => cancelInvite(inv)} className="rounded p-1 text-muted hover:bg-danger-soft hover:text-danger" aria-label={`Cancel invite for ${inv.email}`}>
                              <Trash2 className="size-3.5" />
                            </button>
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              )}
            </div>
          </CardContent>
        </Card>

        {/* AI providers */}
        <Card>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>AI providers</CardTitle>
              <CardDescription>
                Connect your own translation provider. Keys are encrypted on the server and are never sent back to the browser. Manual translation works without any provider.
              </CardDescription>
            </div>
            <Button size="sm" onClick={openAddProvider} disabled={!canManage}><Plus className="size-3.5" /> Add provider</Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {!canManage && providers.length === 0 && <p className="text-xs text-muted">Only owners and admins can configure AI providers.</p>}
            {providers.length === 0 ? (
              <EmptyState
                icon={<Bot className="size-5" />}
                title="No AI provider configured"
                description="Add an OpenAI-compatible endpoint (OpenAI, Ollama, LM Studio, Groq, OpenRouter), LibreTranslate, or Google Cloud Translation. You can keep translating manually without one."
                action={canManage ? <Button onClick={openAddProvider}><Plus className="size-4" /> Add provider</Button> : undefined}
              />
            ) : (
              providers.map((p) => (
                <div key={p.id} className="flex flex-col gap-2 rounded-lg border border-border bg-surface px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[13.5px] font-medium text-foreground">{p.name}</span>
                      <Badge variant="outline">{p.provider_type.replace("_", " ")}</Badge>
                      {p.is_default && <Badge variant="primary">default</Badge>}
                      <Badge variant={p.has_api_key ? "success" : "default"}>
                        <KeyRound className="size-3" /> {p.has_api_key ? "key stored" : "no key"}
                      </Badge>
                    </div>
                    <p className="mt-1 truncate text-xs text-muted">
                      {p.model && <span>Model: {p.model} · </span>}
                      {p.base_url || "provider default URL"}
                    </p>
                  </div>
                  {canManage && (
                    <div className="flex shrink-0 items-center gap-1.5">
                      {!p.is_default && <Button size="sm" variant="ghost" onClick={() => makeDefault(p)}><Check className="size-3.5" /> Make default</Button>}
                      <Button size="sm" variant="secondary" onClick={() => openEditProvider(p)}><Pencil className="size-3.5" /> Edit</Button>
                      <button onClick={() => setDeleteProvider(p)} className="rounded-md p-1.5 text-muted hover:bg-danger-soft hover:text-danger" aria-label={`Delete ${p.name}`}>
                        <Trash2 className="size-4" />
                      </button>
                    </div>
                  )}
                </div>
              ))
            )}
            {overPlan && providers.length > 0 && null}
          </CardContent>
        </Card>

        {/* Activity */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><Activity className="size-4 text-primary" /> Activity log</CardTitle>
            <CardDescription>The latest events in this workspace.</CardDescription>
          </CardHeader>
          <CardContent>
            {activity.length === 0 ? (
              <p className="text-xs text-subtle">No activity yet.</p>
            ) : (
              <ul className="divide-y divide-border/60">
                {activity.map((a) => (
                  <li key={a.id} className="flex flex-col gap-0.5 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
                    <div className="min-w-0">
                      <p className="text-[13px] text-foreground">{a.detail}</p>
                      <p className="mt-0.5 text-[11px] text-subtle">{a.user_name} · {a.action}</p>
                    </div>
                    <span className="shrink-0 text-[11px] text-subtle">{timeAgo(a.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Provider dialog */}
      <Dialog
        open={!!providerDialog}
        onClose={() => setProviderDialog(null)}
        title={providerDialog?.mode === "edit" ? "Edit AI provider" : "Add AI provider"}
        description="API keys are encrypted on the server. Requests go to the provider only when you start an AI translation."
        footer={
          <>
            <Button variant="ghost" onClick={() => setProviderDialog(null)}>Cancel</Button>
            <Button onClick={saveProvider} disabled={providerBusy}>{providerBusy ? <Spinner /> : null} {providerDialog?.mode === "edit" ? "Save provider" : "Add provider"}</Button>
          </>
        }
      >
        <div className="space-y-4">
          <div>
            <Label htmlFor="prov-type">Provider type</Label>
            <Select
              id="prov-type"
              value={providerForm.provider_type}
              onChange={(e) => {
                const type = e.target.value as ProviderForm["provider_type"];
                setProviderForm({ ...providerForm, provider_type: type, model: type === "openai_compatible" ? "gpt-4o-mini" : "" });
              }}
            >
              <option value="openai_compatible">OpenAI-compatible (OpenAI, Ollama, OpenRouter, Groq…)</option>
              <option value="libretranslate">LibreTranslate</option>
              <option value="google_cloud">Google Cloud Translation</option>
            </Select>
          </div>
          <div>
            <Label htmlFor="prov-name">Display name</Label>
            <Input id="prov-name" value={providerForm.name} onChange={(e) => setProviderForm({ ...providerForm, name: e.target.value })} placeholder="My OpenAI account" maxLength={120} />
          </div>
          <div>
            <Label htmlFor="prov-url">Base URL</Label>
            <Input id="prov-url" value={providerForm.base_url} onChange={(e) => setProviderForm({ ...providerForm, base_url: e.target.value })} placeholder={hint.base_url} maxLength={400} />
            <p className="mt-1 text-[11px] text-subtle">{hint.base_url}</p>
          </div>
          {providerForm.provider_type === "openai_compatible" && (
            <div>
              <Label htmlFor="prov-model">Model</Label>
              <Input id="prov-model" value={providerForm.model} onChange={(e) => setProviderForm({ ...providerForm, model: e.target.value })} placeholder={hint.model} maxLength={120} />
              <p className="mt-1 text-[11px] text-subtle">{hint.model}</p>
            </div>
          )}
          <div>
            <Label htmlFor="prov-key">API key {providerDialog?.mode === "edit" ? "(leave empty to keep the current key)" : ""}</Label>
            <Input id="prov-key" type="password" autoComplete="off" value={providerForm.api_key} onChange={(e) => setProviderForm({ ...providerForm, api_key: e.target.value })} placeholder={hint.key} maxLength={500} />
            <p className="mt-1 text-[11px] text-subtle">{hint.key}</p>
          </div>
          <div className="flex items-center justify-between rounded-lg border border-border bg-surface px-3.5 py-3">
            <div>
              <p className="text-[13px] font-medium">Default provider</p>
              <p className="mt-0.5 text-xs text-muted">Used when you start AI translation without choosing a provider.</p>
            </div>
            <Switch checked={providerForm.is_default} onCheckedChange={(v) => setProviderForm({ ...providerForm, is_default: v })} label="Default provider" />
          </div>
        </div>
      </Dialog>

      {/* Delete provider */}
      <Dialog
        open={!!deleteProvider}
        onClose={() => setDeleteProvider(null)}
        title="Delete AI provider?"
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleteProvider(null)}>Cancel</Button>
            <Button variant="danger" onClick={confirmDeleteProvider} disabled={busyAction}>Delete provider</Button>
          </>
        }
      >
        <p className="text-[13px] text-muted">Delete <span className="font-medium text-foreground">{deleteProvider?.name}</span> and its stored key? Existing translations are not changed.</p>
      </Dialog>

      {/* Remove member */}
      <Dialog
        open={!!removeMember}
        onClose={() => setRemoveMember(null)}
        title="Remove member?"
        description="The member loses access to this workspace and its projects."
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setRemoveMember(null)}>Cancel</Button>
            <Button variant="danger" onClick={confirmRemoveMember} disabled={busyAction}>Remove member</Button>
          </>
        }
      >
        <p className="text-[13px] text-muted">Remove <span className="font-medium text-foreground">{removeMember?.name}</span> ({removeMember?.email})?</p>
      </Dialog>
    </div>
  );
}

"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Activity, ArrowRight, CheckCircle2, Clock, FileCode2, FolderKanban, Languages, Plus, Sparkles } from "lucide-react";
import { CreateProjectDialog } from "@/components/create-project-dialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge, EmptyState, PageHeader, Progress, Skeleton } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { languageName } from "@/lib/languages";
import type { DashboardData } from "@/lib/types";
import { formatNumber, timeAgo } from "@/lib/utils";

function StatCard({ label, value, hint, icon: Icon, tone = "primary" }: { label: string; value: string; hint?: string; icon: React.ElementType; tone?: "primary" | "accent" | "success" | "warning" }) {
  const tones = {
    primary: "border-primary/25 bg-primary-soft text-[#c4b5fd]",
    accent: "border-accent/25 bg-accent-soft text-accent",
    success: "border-success/25 bg-success/10 text-success",
    warning: "border-warning/25 bg-warning/10 text-warning",
  };
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium text-muted">{label}</p>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{value}</p>
          {hint && <p className="mt-1 truncate text-xs text-subtle">{hint}</p>}
        </div>
        <span className={`flex size-9 shrink-0 items-center justify-center rounded-lg border ${tones[tone]}`}>
          <Icon className="size-4" />
        </span>
      </div>
    </Card>
  );
}

export default function DashboardPage() {
  const { user, workspace, refresh } = useAuth();
  const router = useRouter();
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);

  const load = useCallback(async () => {
    try {
      setError(null);
      setData(await api<DashboardData>("/api/dashboard"));
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) {
    return (
      <div className="rounded-xl border border-danger/30 bg-danger-soft p-4 text-sm text-danger">
        {error}{" "}
        <button onClick={load} className="underline">Try again</button>
      </div>
    );
  }

  if (!data || !workspace) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-56" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}
        </div>
        <Skeleton className="h-64" />
      </div>
    );
  }

  const { stats, recent_projects, recent_activity } = data;
  const totalSlots = stats.total_strings * stats.total_target_languages;
  const overall = totalSlots ? Math.round((stats.translated_strings / totalSlots) * 100) : 0;
  const aiPct = stats.ai_chars_limit ? Math.round((stats.ai_chars_used / stats.ai_chars_limit) * 100) : 0;

  return (
    <div>
      <PageHeader
        title={`Welcome back, ${user?.name.split(" ")[0] ?? "there"}`}
        description={`${data.workspace.name} · ${data.workspace.plan_name} plan`}
        actions={
          <Button onClick={() => setDialogOpen(true)}>
            <Plus className="size-4" /> New project
          </Button>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Total projects" value={formatNumber(stats.total_projects)} hint={`${workspace.limits.max_projects ?? "∞"} allowed on your plan`} icon={FolderKanban} />
        <StatCard label="Total strings" value={formatNumber(stats.total_strings)} hint={`${stats.total_target_languages} target language${stats.total_target_languages === 1 ? "" : "s"}`} icon={Languages} tone="accent" />
        <StatCard label="Completed translations" value={formatNumber(stats.completed_translations)} hint="Approved by a reviewer" icon={CheckCircle2} tone="success" />
        <StatCard label="Pending translations" value={formatNumber(stats.pending_translations)} hint={`${formatNumber(stats.translated_strings)} translated, not yet approved`} icon={Clock} tone="warning" />
      </div>

      {stats.total_projects === 0 ? (
        <div className="mt-8">
          <EmptyState
            icon={<Sparkles className="size-5" />}
            title="Create your first localization project"
            description="Add your game, pick target languages, and import a file. JSON, CSV, PO, XLIFF, RESX, XML, YAML and TXT are supported."
            action={<Button onClick={() => setDialogOpen(true)}><Plus className="size-4" /> New project</Button>}
          />
          <div className="mx-auto mt-6 grid max-w-3xl gap-3 sm:grid-cols-3">
            {[
              { n: "1", t: "Create a project", d: "Choose your source language and targets." },
              { n: "2", t: "Import a file", d: "Strings and metadata are extracted safely." },
              { n: "3", t: "Translate and export", d: "Manual, AI-assisted, QA-checked, same format." },
            ].map((s) => (
              <div key={s.n} className="rounded-lg border border-border bg-card p-4">
                <span className="font-mono text-xs text-primary">0{s.n}</span>
                <p className="mt-1.5 text-[13.5px] font-medium">{s.t}</p>
                <p className="mt-1 text-xs leading-relaxed text-muted">{s.d}</p>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <>
          <div className="mt-6 grid gap-4 lg:grid-cols-[1.6fr_1fr]">
            <Card>
              <CardHeader className="flex-row items-center justify-between">
                <CardTitle>Recent projects</CardTitle>
                <Link href="/projects" className="inline-flex items-center gap-1 text-xs text-[#a78bfa] hover:underline">
                  All projects <ArrowRight className="size-3" />
                </Link>
              </CardHeader>
              <CardContent className="space-y-1">
                {recent_projects.map((p) => (
                  <Link
                    key={p.id}
                    href={`/projects/${p.id}`}
                    className="group flex flex-col gap-3 rounded-lg border border-transparent px-3 py-3 transition-colors hover:border-border hover:bg-elevated/60 sm:flex-row sm:items-center"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <p className="truncate text-[14px] font-medium text-foreground">{p.name}</p>
                        <span className="shrink-0 text-[11px] text-subtle">{p.total_strings.toLocaleString()} strings</span>
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5">
                        {p.languages.length === 0 && <span className="text-xs text-subtle">No target languages</span>}
                        {p.languages.map((l) => (
                          <span key={l.code} className="flex items-center gap-2 text-[11.5px] text-muted">
                            <span className="w-20 truncate">{languageName(l.code)}</span>
                            <span className="h-1.5 w-16 overflow-hidden rounded-full bg-elevated">
                              <span className="block h-full rounded-full bg-primary" style={{ width: `${l.progress}%` }} />
                            </span>
                            <span className="w-8 text-right tabular-nums text-subtle">{Math.round(l.progress)}%</span>
                          </span>
                        ))}
                      </div>
                    </div>
                    <span className="shrink-0 text-[11px] text-subtle">{timeAgo(p.updated_at)}</span>
                  </Link>
                ))}
              </CardContent>
            </Card>

            <div className="space-y-4">
              <Card className="p-5">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-medium text-muted">Overall translation progress</p>
                  <span className="text-lg font-semibold text-foreground">{overall}%</span>
                </div>
                <Progress value={overall} className="mt-3" />
                <p className="mt-2 text-xs text-subtle">
                  {formatNumber(stats.translated_strings)} of {formatNumber(totalSlots)} string-language pairs translated
                </p>
                <div className="mt-4 border-t border-border pt-4">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-muted">AI characters this month</span>
                    <span className="text-foreground">{formatNumber(stats.ai_chars_used)} / {formatNumber(stats.ai_chars_limit)}</span>
                  </div>
                  <Progress value={aiPct} tone="accent" className="mt-2" />
                </div>
              </Card>
              <Card>
                <CardHeader className="flex-row items-center gap-2">
                  <Activity className="size-4 text-primary" />
                  <CardTitle>Recent activity</CardTitle>
                </CardHeader>
                <CardContent>
                  {recent_activity.length === 0 ? (
                    <p className="text-xs text-subtle">No activity yet.</p>
                  ) : (
                    <ul className="space-y-3">
                      {recent_activity.slice(0, 7).map((a) => (
                        <li key={a.id} className="flex items-start gap-2.5">
                          <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-primary" />
                          <div className="min-w-0">
                            <p className="text-[12.5px] leading-snug text-foreground">{a.detail}</p>
                            <p className="mt-0.5 text-[11px] text-subtle">
                              {a.user_name} · {timeAgo(a.created_at)}
                              {a.project_name ? ` · ${a.project_name}` : ""}
                            </p>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            </div>
          </div>

          <div className="mt-6 grid gap-4 sm:grid-cols-3">
            <Link href="/projects" className="rounded-xl border border-border bg-card p-5 transition-colors hover:border-primary/40">
              <FileCode2 className="size-5 text-primary" />
              <p className="mt-3 text-[14px] font-medium">Import more files</p>
              <p className="mt-1 text-xs leading-relaxed text-muted">Upload files to an existing project and keep translating.</p>
            </Link>
            <Link href="/workspace" className="rounded-xl border border-border bg-card p-5 transition-colors hover:border-primary/40">
              <Sparkles className="size-5 text-accent" />
              <p className="mt-3 text-[14px] font-medium">Connect an AI provider</p>
              <p className="mt-1 text-xs leading-relaxed text-muted">Use your own API key, a local model, or LibreTranslate.</p>
            </Link>
            <Link href="/settings" className="rounded-xl border border-border bg-card p-5 transition-colors hover:border-primary/40">
              <Badge variant="primary">{workspace.plan_name}</Badge>
              <p className="mt-2.5 text-[14px] font-medium">Plan &amp; usage</p>
              <p className="mt-1 text-xs leading-relaxed text-muted">Check limits and upgrade options for your workspace.</p>
            </Link>
          </div>
        </>
      )}

      <CreateProjectDialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        onCreated={async (p) => {
          await refresh();
          await load();
          router.push(`/projects/${p.id}/files`);
        }}
        maxLanguages={workspace.limits.max_languages}
        maxProjects={workspace.limits.max_projects}
        currentProjects={stats.total_projects}
      />
    </div>
  );
}

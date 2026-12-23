"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, BookOpen, CheckCircle2, Download, FileText, Languages, ListChecks, PenLine, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge, Progress, Skeleton } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { languageName } from "@/lib/languages";
import type { Project } from "@/lib/types";
import { formatNumber, STATUS_META, type TranslationStatus } from "@/lib/utils";

export default function ProjectOverviewPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Project>(`/api/projects/${id}`)
      .then(setProject)
      .catch((err) => setError(errorMessage(err)));
  }, [id]);

  if (error) return <div className="rounded-xl border border-danger/30 bg-danger-soft p-4 text-sm text-danger">{error}</div>;
  if (!project) {
    return (
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)}</div>
        <Skeleton className="h-56" />
      </div>
    );
  }

  const targets = project.languages.filter((l) => !l.is_source);
  const base = `/projects/${id}`;
  const slots = targets.reduce((s, l) => s + l.stats.total, 0);
  const translated = targets.reduce((s, l) => s + l.stats.translated, 0);
  const approved = targets.reduce((s, l) => s + (l.stats.approved ?? 0), 0);
  const overall = slots ? Math.round((translated / slots) * 100) : 0;

  const steps = [
    { done: project.files > 0, label: "Import at least one localization file", href: `${base}/files`, action: "Files" },
    { done: translated > 0, label: "Translate strings manually or with AI", href: `${base}/editor`, action: "Editor" },
    { done: targets.length > 0 && approved > 0, label: "Review and approve translations", href: `${base}/editor?status=in_review`, action: "Review" },
    { done: false, label: "Run QA and fix errors", href: `${base}/qa`, action: "QA" },
    { done: false, label: "Export files in the original format", href: `${base}/export`, action: "Export" },
  ];

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-5">
          <p className="text-xs text-muted">Translatable strings</p>
          <p className="mt-2 text-2xl font-semibold">{formatNumber(project.total_strings)}</p>
          <p className="mt-1 text-xs text-subtle">{formatNumber(project.metadata_strings ?? 0)} metadata values kept unchanged</p>
        </Card>
        <Card className="p-5">
          <p className="text-xs text-muted">Files</p>
          <p className="mt-2 text-2xl font-semibold">{project.files}</p>
          <p className="mt-1 text-xs text-subtle">{formatNumber(project.duplicate_strings ?? 0)} duplicate source strings</p>
        </Card>
        <Card className="p-5">
          <p className="text-xs text-muted">Target languages</p>
          <p className="mt-2 text-2xl font-semibold">{targets.length}</p>
          <p className="mt-1 text-xs text-subtle">from {languageName(project.source_language)}</p>
        </Card>
        <Card className="p-5">
          <p className="text-xs text-muted">Overall progress</p>
          <p className="mt-2 text-2xl font-semibold">{overall}%</p>
          <Progress value={overall} className="mt-2.5" />
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1.6fr_1fr]">
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>Language progress</CardTitle>
            <Link href={`${base}/settings`} className="text-xs text-[#a78bfa] hover:underline">Language settings</Link>
          </CardHeader>
          <CardContent className="space-y-4">
            {targets.length === 0 && (
              <p className="rounded-lg border border-dashed border-border px-4 py-6 text-center text-sm text-muted">
                No target languages yet. Add one in <Link href={`${base}/settings`} className="text-[#a78bfa] underline">project settings</Link>.
              </p>
            )}
            {targets.map((l) => {
              const s = l.stats;
              return (
                <div key={l.code} className="rounded-lg border border-border bg-surface p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-[14px] font-medium text-foreground">{languageName(l.code)}</span>
                      <span className="font-mono text-[11px] text-subtle">{l.code}</span>
                      {l.tone !== "neutral" && <Badge variant="outline">{l.tone}</Badge>}
                      {l.formality !== "neutral" && <Badge variant="outline">{l.formality}</Badge>}
                    </div>
                    <span className="text-sm font-medium">{Math.round(s.progress)}%</span>
                  </div>
                  <Progress value={s.progress} className="mt-2.5" tone={s.progress >= 100 ? "success" : "primary"} />
                  <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[12px] text-muted">
                    <span>{formatNumber(s.translated)} / {formatNumber(s.total)} translated</span>
                    <span className="text-success">{formatNumber(s.approved ?? 0)} approved</span>
                    <span className="text-warning">{formatNumber(s.in_review ?? 0)} in review</span>
                    <span className="text-accent">{formatNumber(s.ai_draft ?? 0)} AI drafts</span>
                    <span className="text-danger">{formatNumber(s.needs_changes ?? 0)} need changes</span>
                    <span className="text-subtle">{formatNumber(s.untranslated ?? 0)} untranslated</span>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Link href={`${base}/editor?lang=${l.code}`}><Button size="sm" variant="secondary"><PenLine className="size-3.5" /> Open editor</Button></Link>
                    <Link href={`${base}/qa?lang=${l.code}`}><Button size="sm" variant="ghost"><ListChecks className="size-3.5" /> QA report</Button></Link>
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader><CardTitle>Workflow</CardTitle></CardHeader>
            <CardContent className="space-y-2.5">
              {steps.map((step, i) => (
                <div key={step.label} className="flex items-center gap-3">
                  {step.done ? (
                    <CheckCircle2 className="size-4 shrink-0 text-success" />
                  ) : (
                    <span className="flex size-4 shrink-0 items-center justify-center rounded-full border border-border-strong font-mono text-[9px] text-subtle">{i + 1}</span>
                  )}
                  <span className="flex-1 text-[13px] text-muted">{step.label}</span>
                  <Link href={step.href} className="inline-flex items-center gap-1 text-xs text-[#a78bfa] hover:underline">
                    {step.action} <ArrowRight className="size-3" />
                  </Link>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>Quick actions</CardTitle></CardHeader>
            <CardContent className="grid grid-cols-2 gap-2">
              <Link href={`${base}/files`}><Button variant="secondary" className="w-full justify-start"><FileText className="size-4" /> Upload files</Button></Link>
              <Link href={`${base}/editor`}><Button variant="secondary" className="w-full justify-start"><PenLine className="size-4" /> Translate</Button></Link>
              <Link href={`${base}/glossary`}><Button variant="secondary" className="w-full justify-start"><BookOpen className="size-4" /> Glossary</Button></Link>
              <Link href={`${base}/qa`}><Button variant="secondary" className="w-full justify-start"><ListChecks className="size-4" /> Run QA</Button></Link>
              <Link href={`${base}/export`} className="col-span-2"><Button variant="secondary" className="w-full justify-start"><Download className="size-4" /> Export translations</Button></Link>
            </CardContent>
          </Card>

          <Card className="p-5">
            <div className="flex items-center gap-2 text-[13px] font-medium text-foreground"><Sparkles className="size-4 text-accent" /> Status legend</div>
            <div className="mt-3 flex flex-wrap gap-2">
              {(Object.keys(STATUS_META) as TranslationStatus[]).map((s) => (
                <span key={s} className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium ${STATUS_META[s].badge}`}>
                  <span className={`size-1.5 rounded-full ${STATUS_META[s].dot}`} /> {STATUS_META[s].label}
                </span>
              ))}
            </div>
            <p className="mt-3 flex items-center gap-1.5 text-xs text-subtle"><Languages className="size-3.5" /> RTL languages such as Arabic use right-to-left editing and preview in the editor.</p>
          </Card>
        </div>
      </div>
    </div>
  );
}

"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, AlertTriangle, ArrowUpRight, Info, ListChecks, Play, RefreshCw, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { EmptyState, Spinner } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, errorMessage } from "@/lib/api";
import { languageName } from "@/lib/languages";
import type { Project, QAFindingsResponse } from "@/lib/types";
import { cn, formatNumber, SEVERITY_META, timeAgo } from "@/lib/utils";

const SEVERITIES = ["all", "error", "warning", "info"] as const;

const RULE_LABELS: Record<string, string> = {
  missing_translation: "Missing translation",
  empty_translation: "Empty translation",
  missing_placeholder: "Missing placeholder",
  extra_placeholder: "Extra placeholder",
  broken_tags: "Broken formatting tags",
  untranslated: "Untranslated (same as source)",
  duplicate_translation: "Duplicate translation",
  too_long: "Suspiciously long",
  terminology: "Glossary terminology",
  whitespace: "Whitespace mismatch",
  rtl_script_missing: "Missing Arabic/Hebrew script",
  arabic_punctuation: "Arabic punctuation",
  arabic_digits_mixed: "Mixed digit systems",
  arabic_kashida: "Kashida (tatweel)",
  arabic_punctuation_spacing: "Space before Arabic punctuation",
  bidi_mixed_scripts: "Mixed Arabic/English bidi",
  bidi_control_chars: "Bidi control characters",
  arabic_mostly_latin: "Mostly Latin text",
  arabic_whitespace_edges: "Edge whitespace",
};

export default function QAPage() {
  const params = useParams<{ id: string }>();
  const projectId = params.id;
  const { toast } = useToast();

  const [project, setProject] = useState<Project | null>(null);
  const [reports, setReports] = useState<{ language_code: string; report: QAFindingsResponse["report"] }[]>([]);
  const [lang, setLang] = useState("");
  const [severity, setSeverity] = useState<(typeof SEVERITIES)[number]>("all");
  const [rule, setRule] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<QAFindingsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const initialised = useRef(false);

  const targets = useMemo(() => (project?.languages ?? []).filter((l) => !l.is_source), [project]);

  useEffect(() => {
    let alive = true;
    Promise.all([
      api<Project>(`/api/projects/${projectId}`),
      api<{ language_code: string; report: QAFindingsResponse["report"] }[]>(`/api/projects/${projectId}/qa`),
    ])
      .then(([p, r]) => {
        if (!alive) return;
        setProject(p);
        setReports(r);
        const codes = p.languages.filter((l) => !l.is_source).map((l) => l.code).sort();
        const q = new URLSearchParams(window.location.search).get("lang");
        setLang(q && codes.includes(q) ? q : codes[0] ?? "");
        initialised.current = true;
      })
      .catch((err) => toast({ title: "Could not load QA data", description: errorMessage(err), variant: "error" }));
    return () => {
      alive = false;
    };
  }, [projectId, toast]);

  const loadFindings = useCallback(async () => {
    if (!lang) return;
    setLoading(true);
    try {
      const qs = new URLSearchParams({ language_code: lang, page: String(page), page_size: "25" });
      if (severity !== "all") qs.set("severity", severity);
      if (rule) qs.set("rule", rule);
      const res = await api<QAFindingsResponse>(`/api/projects/${projectId}/qa/findings?${qs.toString()}`);
      setData(res);
    } catch (err) {
      toast({ title: "Could not load findings", description: errorMessage(err), variant: "error" });
    } finally {
      setLoading(false);
    }
  }, [lang, page, severity, rule, projectId, toast]);

  useEffect(() => {
    if (!initialised.current || !lang) return;
    void loadFindings();
  }, [lang, page, severity, rule, loadFindings]);

  useEffect(() => {
    setPage(1);
  }, [lang, severity, rule]);

  async function runQA() {
    setRunning(true);
    try {
      if (!lang) return;
      const res = await api<{ reports: NonNullable<QAFindingsResponse["report"]>[] }>(`/api/projects/${projectId}/qa`, {
        method: "POST",
        body: { language_code: lang },
      });
      const r = res.reports[0];
      toast({
        title: `QA finished for ${languageName(lang)}`,
        description: `${r.error_count} error(s), ${r.warning_count} warning(s), ${r.info_count} info.`,
        variant: r.error_count > 0 ? "default" : "success",
      });
      const updated = await api<{ language_code: string; report: QAFindingsResponse["report"] }[]>(`/api/projects/${projectId}/qa`);
      setReports(updated);
      setRule("");
      await loadFindings();
    } catch (err) {
      toast({ title: "QA failed", description: errorMessage(err), variant: "error" });
    } finally {
      setRunning(false);
    }
  }

  const report = data?.report ?? null;
  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const currentReportSummary = reports.find((r) => r.language_code === lang)?.report ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <span className="flex size-9 items-center justify-center rounded-lg border border-primary/25 bg-primary-soft text-[#c4b5fd]"><ListChecks className="size-4" /></span>
          <div>
            <p className="text-[14px] font-medium">Deterministic QA engine</p>
            <p className="text-xs text-muted">Checks placeholders, tags, terminology, duplicates, length and Arabic RTL rules. No AI is used.</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Select value={lang} onChange={(e) => { setLang(e.target.value); setRule(""); }} className="w-44">
            {targets.map((l) => <option key={l.code} value={l.code}>{languageName(l.code)} ({l.code})</option>)}
          </Select>
          <Button onClick={runQA} disabled={running || !lang}>
            {running ? <Spinner /> : <Play className="size-4" />} {currentReportSummary ? "Rerun QA" : "Run QA"}
          </Button>
        </div>
      </div>

      {targets.length === 0 ? (
        <EmptyState icon={<ListChecks className="size-5" />} title="No target languages" description="Add a target language in project settings to run QA." />
      ) : !currentReportSummary ? (
        <EmptyState
          icon={<ShieldCheck className="size-5" />}
          title={`No QA report for ${languageName(lang)} yet`}
          description="Run QA to check every translated string. You can run it again after edits."
          action={<Button onClick={runQA} disabled={running}>{running ? <Spinner /> : <Play className="size-4" />} Run QA now</Button>}
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4">
              <p className="flex items-center gap-1.5 text-xs text-danger"><AlertCircle className="size-3.5" /> Errors</p>
              <p className="mt-2 text-2xl font-semibold">{formatNumber(currentReportSummary.error_count)}</p>
            </Card>
            <Card className="p-4">
              <p className="flex items-center gap-1.5 text-xs text-warning"><AlertTriangle className="size-3.5" /> Warnings</p>
              <p className="mt-2 text-2xl font-semibold">{formatNumber(currentReportSummary.warning_count)}</p>
            </Card>
            <Card className="p-4">
              <p className="flex items-center gap-1.5 text-xs text-accent"><Info className="size-3.5" /> Info</p>
              <p className="mt-2 text-2xl font-semibold">{formatNumber(currentReportSummary.info_count)}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-muted">Coverage</p>
              <p className="mt-2 text-2xl font-semibold">{currentReportSummary.translated_count} / {currentReportSummary.total_strings}</p>
              <p className="mt-1 text-[11px] text-subtle">Last run {timeAgo(currentReportSummary.created_at)}</p>
            </Card>
          </div>

          {reports.length > 1 && (
            <div className="flex flex-wrap gap-2">
              {reports.map((r) => (
                <button
                  key={r.language_code}
                  onClick={() => { setLang(r.language_code); setRule(""); }}
                  className={cn("rounded-lg border px-3 py-1.5 text-xs transition-colors", r.language_code === lang ? "border-primary/50 bg-primary-soft text-[#e0d6ff]" : "border-border bg-card text-muted hover:text-foreground")}
                >
                  {languageName(r.language_code)}: {r.report ? `${r.report.error_count}E · ${r.report.warning_count}W` : "not run"}
                </button>
              ))}
            </div>
          )}

          <Card>
            <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Findings</CardTitle>
                <CardDescription>
                  {data ? `${formatNumber(data.total)} finding(s) shown` : ""} {report && `· report for ${languageName(lang)}`}
                </CardDescription>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="flex rounded-lg border border-border bg-surface p-0.5">
                  {SEVERITIES.map((s) => (
                    <button
                      key={s}
                      onClick={() => setSeverity(s)}
                      className={cn("rounded-md px-2.5 py-1 text-xs capitalize transition-colors", severity === s ? "bg-elevated text-foreground" : "text-muted hover:text-foreground")}
                    >
                      {s} {data && s !== "all" ? <span className="text-subtle">{data.severity_counts[s]}</span> : null}
                    </button>
                  ))}
                </div>
                <Select value={rule} onChange={(e) => setRule(e.target.value)} className="h-8 w-52 text-xs">
                  <option value="">All rules</option>
                  {Object.keys(data?.rule_counts ?? {}).sort().map((r) => (
                    <option key={r} value={r}>{RULE_LABELS[r] ?? r} ({data?.rule_counts[r]})</option>
                  ))}
                </Select>
                <Button variant="ghost" size="icon-sm" onClick={loadFindings} aria-label="Refresh findings"><RefreshCw className={cn("size-3.5", loading && "animate-spin")} /></Button>
              </div>
            </CardHeader>
            <div className="px-4 pb-4">
              {loading && !data ? (
                <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted"><Spinner /> Loading findings…</div>
              ) : !data || data.items.length === 0 ? (
                <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-border py-10 text-center">
                  <ShieldCheck className="size-6 text-success" />
                  <p className="text-sm font-medium text-foreground">No findings match these filters</p>
                  <p className="text-xs text-muted">The report is clean for this selection.</p>
                </div>
              ) : (
                <div className="space-y-2">
                  {data.items.map((f) => (
                    <div key={f.id} className="rounded-lg border border-border bg-surface p-3.5">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="flex min-w-0 flex-wrap items-center gap-2">
                          <span className={cn("rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase", SEVERITY_META[f.severity]?.badge)}>{f.severity}</span>
                          <span className="rounded-md border border-border bg-elevated px-1.5 py-0.5 text-[11px] text-muted">{RULE_LABELS[f.rule] ?? f.rule}</span>
                          <span className="truncate font-mono text-[11px] text-subtle">{f.key}</span>
                        </div>
                        <Link
                          href={`/projects/${projectId}/editor?lang=${lang}&file=${f.file_id}&string=${f.string_id}`}
                          className="inline-flex items-center gap-1 text-xs text-[#a78bfa] hover:underline"
                        >
                          Open in editor <ArrowUpRight className="size-3" />
                        </Link>
                      </div>
                      <p className="mt-2 text-[13.5px] font-medium text-foreground">{f.message}</p>
                      <div className="mt-2.5 grid gap-2 text-[12.5px] sm:grid-cols-2">
                        <div className="rounded-md border border-border bg-card px-2.5 py-2">
                          <p className="mb-0.5 text-[10px] font-semibold uppercase tracking-wider text-subtle">Source</p>
                          <p dir="auto" className="leading-relaxed text-muted">{f.source_text}</p>
                        </div>
                        <div className="rounded-md border border-border bg-card px-2.5 py-2">
                          <p className="mb-0.5 text-[10px] font-semibold uppercase tracking-wider text-subtle">Translation</p>
                          <p dir={lang.startsWith("ar") ? "rtl" : "auto"} className={cn("leading-relaxed text-foreground", lang.startsWith("ar") && "font-arabic text-right")}>
                            {f.translation_text || <span className="italic text-subtle">(empty)</span>}
                          </p>
                        </div>
                      </div>
                      {f.suggestion && (
                        <p className="mt-2 rounded-md border border-primary/25 bg-primary-soft/60 px-2.5 py-1.5 text-[12.5px] leading-relaxed text-[#d8ccff]">
                          <span className="font-medium">Suggested fix:</span> {f.suggestion}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {data && data.total > 0 && (
                <div className="mt-4 flex items-center justify-between text-xs text-muted">
                  <span>Page {data.page} of {totalPages}</span>
                  <div className="flex gap-1.5">
                    <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))}>Previous</Button>
                    <Button size="sm" variant="secondary" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</Button>
                  </div>
                </div>
              )}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}

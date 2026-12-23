"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Download, FileArchive, FileText, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner, Switch } from "@/components/ui/primitives";
import { Table, TableWrap, Td, Th } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";
import { ApiError, api, apiDownload, errorMessage, saveBlob } from "@/lib/api";
import { languageName } from "@/lib/languages";
import type { ExportPlan, Project, UploadedFile } from "@/lib/types";
import { cn, formatNumber } from "@/lib/utils";

type ExportError = { language?: string | null; filename?: string | null; key?: string | null; code?: string; message: string };

export default function ExportPage() {
  const params = useParams<{ id: string }>();
  const projectId = params.id;
  const { toast } = useToast();

  const [project, setProject] = useState<Project | null>(null);
  const [files, setFiles] = useState<UploadedFile[]>([]);
  const [langs, setLangs] = useState<string[]>([]);
  const [fileIds, setFileIds] = useState<string[]>([]);
  const [allowUntranslated, setAllowUntranslated] = useState(false);
  const [plan, setPlan] = useState<ExportPlan | null>(null);
  const [validating, setValidating] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [blockErrors, setBlockErrors] = useState<ExportError[] | null>(null);
  const [initialised, setInitialised] = useState(false);

  const targets = useMemo(() => (project?.languages ?? []).filter((l) => !l.is_source), [project]);

  useEffect(() => {
    let alive = true;
    Promise.all([api<Project>(`/api/projects/${projectId}`), api<UploadedFile[]>(`/api/projects/${projectId}/files`)])
      .then(([p, f]) => {
        if (!alive) return;
        setProject(p);
        setFiles(f);
        setLangs(p.languages.filter((l) => !l.is_source).map((l) => l.code).sort());
        setFileIds(f.map((x) => x.id));
        setInitialised(true);
      })
      .catch((err) => toast({ title: "Could not load export data", description: errorMessage(err), variant: "error" }));
    return () => {
      alive = false;
    };
  }, [projectId, toast]);

  const payload = useMemo(
    () => ({ languages: langs, file_ids: fileIds, allow_untranslated: allowUntranslated }),
    [langs, fileIds, allowUntranslated],
  );

  const validate = useCallback(async () => {
    if (!initialised) return;
    setValidating(true);
    setBlockErrors(null);
    try {
      const res = await api<ExportPlan>(`/api/projects/${projectId}/exports/validate`, { method: "POST", body: payload });
      setPlan(res);
    } catch (err) {
      toast({ title: "Validation failed", description: errorMessage(err), variant: "error" });
    } finally {
      setValidating(false);
    }
  }, [initialised, projectId, payload, toast]);

  useEffect(() => {
    const t = setTimeout(() => void validate(), 250);
    return () => clearTimeout(t);
  }, [validate]);

  function toggleLang(code: string) {
    setLangs((prev) => (prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code].sort()));
  }

  function toggleFile(id: string) {
    setFileIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  async function download() {
    setDownloading(true);
    setBlockErrors(null);
    try {
      const { blob, filename } = await apiDownload(`/api/projects/${projectId}/exports/download`, payload);
      saveBlob(blob, filename);
      toast({ title: "Export ready", description: filename, variant: "success" });
    } catch (err) {
      if (err instanceof ApiError) {
        const detail = err.detail as { detail?: { errors?: ExportError[]; message?: string } } | { errors?: ExportError[]; message?: string } | undefined;
        const d = (detail && "detail" in (detail as object) ? (detail as { detail?: { errors?: ExportError[]; message?: string } }).detail : detail) as { errors?: ExportError[]; message?: string } | undefined;
        if (d?.errors?.length) setBlockErrors(d.errors);
        toast({ title: "Export blocked", description: err.message, variant: "error" });
      } else {
        toast({ title: "Export blocked", description: errorMessage(err), variant: "error" });
      }
    } finally {
      setDownloading(false);
    }
  }

  if (!project) {
    return <div className="flex items-center gap-2 py-14 text-sm text-muted"><Spinner /> Loading export center…</div>;
  }

  if (targets.length === 0 || files.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-border px-6 py-12 text-center">
        <FileArchive className="mx-auto size-6 text-primary" />
        <h3 className="mt-3 text-[15px] font-semibold">Nothing to export yet</h3>
        <p className="mx-auto mt-1.5 max-w-md text-sm leading-relaxed text-muted">
          {files.length === 0 ? "Import at least one localization file first." : "Add a target language in project settings first."}
        </p>
        <Link href={files.length === 0 ? `/projects/${projectId}/files` : `/projects/${projectId}/settings`} className="mt-4 inline-block">
          <Button>{files.length === 0 ? "Go to Files" : "Project settings"}</Button>
        </Link>
      </div>
    );
  }

  const multiOutput = langs.length * fileIds.length > 1;
  const errorsShown = blockErrors ?? plan?.errors ?? [];
  const warningsShown = plan?.warnings ?? [];
  const canDownload = langs.length > 0 && fileIds.length > 0 && !validating && (plan?.ok || allowUntranslated || !!blockErrors);

  return (
    <div className="grid gap-5 lg:grid-cols-[320px_minmax(0,1fr)]">
      <div className="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>Export options</CardTitle>
            <CardDescription>Files are rebuilt from the original upload. Keys, nesting, comments and metadata are preserved.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-subtle">Languages</p>
              <div className="space-y-1.5">
                {targets.map((l) => {
                  const s = l.stats;
                  return (
                    <label key={l.code} className="flex cursor-pointer items-center gap-2.5 rounded-md border border-border bg-surface px-3 py-2 text-[13px] hover:border-border-strong">
                      <input type="checkbox" checked={langs.includes(l.code)} onChange={() => toggleLang(l.code)} className="size-3.5 accent-[#8b5cf6]" />
                      <span className="flex-1">{languageName(l.code)}</span>
                      <span className={cn("text-[11px] tabular-nums", s.translated >= s.total && s.total > 0 ? "text-success" : "text-warning")}>
                        {s.translated}/{s.total}
                      </span>
                    </label>
                  );
                })}
              </div>
            </div>
            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-subtle">Files</p>
              <div className="space-y-1.5">
                {files.map((f) => (
                  <label key={f.id} className="flex cursor-pointer items-center gap-2.5 rounded-md border border-border bg-surface px-3 py-2 text-[13px] hover:border-border-strong">
                    <input type="checkbox" checked={fileIds.includes(f.id)} onChange={() => toggleFile(f.id)} className="size-3.5 accent-[#8b5cf6]" />
                    <FileText className="size-3.5 shrink-0 text-muted" />
                    <span className="flex-1 truncate">{f.filename}</span>
                    <span className="text-[10.5px] text-subtle">{f.format_label}</span>
                  </label>
                ))}
              </div>
            </div>
            <div className="flex items-start justify-between gap-3 rounded-lg border border-border bg-surface px-3.5 py-3">
              <div>
                <p className="text-[13px] font-medium">Export untranslated strings as source</p>
                <p className="mt-0.5 text-xs leading-relaxed text-muted">If off, export is blocked when a string has no translation. If on, the original source text is written for that entry (never empty).</p>
              </div>
              <Switch checked={allowUntranslated} onCheckedChange={setAllowUntranslated} label="Allow untranslated strings" />
            </div>
            <Button className="w-full" onClick={download} disabled={!canDownload || downloading}>
              {downloading ? <Spinner /> : multiOutput ? <FileArchive className="size-4" /> : <Download className="size-4" />}
              {multiOutput ? "Download ZIP" : "Download file"}
            </Button>
            {multiOutput && !(plan?.zip_available ?? true) && (
              <p className="text-xs leading-relaxed text-warning">ZIP export needs the Indie plan or higher. Select one file and one language to download a single file on your current plan.</p>
            )}
            <Button variant="secondary" className="w-full" onClick={validate} disabled={validating}>
              {validating ? <Spinner /> : <ShieldCheck className="size-4" />} Validate export
            </Button>
          </CardContent>
        </Card>
      </div>

      <div className="space-y-4">
        <Card>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Validation</CardTitle>
              <CardDescription>Checked before every download: missing translations, placeholders and tags.</CardDescription>
            </div>
            {validating ? (
              <span className="flex items-center gap-1.5 text-xs text-muted"><Spinner className="size-3.5" /> Checking…</span>
            ) : plan?.ok ? (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-success/30 bg-success/10 px-2 py-1 text-xs font-medium text-success"><CheckCircle2 className="size-3.5" /> Ready to export</span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-danger/30 bg-danger-soft px-2 py-1 text-xs font-medium text-danger"><AlertTriangle className="size-3.5" /> {errorsShown.length} error(s)</span>
            )}
          </CardHeader>
          <CardContent className="space-y-4">
            {plan && plan.files.length > 0 && (
              <TableWrap>
                <Table>
                  <thead>
                    <tr><Th>Language</Th><Th>File</Th><Th>Format</Th><Th>Translated</Th></tr>
                  </thead>
                  <tbody>
                    {plan.files.map((f, i) => (
                      <tr key={`${f.file_id}-${f.language}-${i}`}>
                        <Td>{languageName(f.language)}</Td>
                        <Td className="font-medium">{f.filename}</Td>
                        <Td>{f.format.toUpperCase()}</Td>
                        <Td>
                          <span className={cn("tabular-nums", f.translated === f.strings ? "text-success" : "text-warning")}>{formatNumber(f.translated)} / {formatNumber(f.strings)}</span>
                        </Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              </TableWrap>
            )}

            {errorsShown.length > 0 && (
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-danger">Errors ({errorsShown.length}{(plan?.truncated ?? 0) > 0 ? `+, ${plan?.truncated} more hidden` : ""})</p>
                <div className="max-h-64 space-y-1.5 overflow-y-auto pr-1 scrollbar-thin">
                  {errorsShown.slice(0, 100).map((e, i) => (
                    <div key={i} className="flex flex-wrap items-start gap-x-2 gap-y-0.5 rounded-md border border-danger/25 bg-danger-soft/70 px-2.5 py-1.5 text-[12px] leading-relaxed text-danger">
                      {e.language && <span className="font-semibold">{languageName(e.language)}</span>}
                      {e.filename && <span className="text-foreground">{e.filename}</span>}
                      {e.key && <span className="font-mono text-[11px] opacity-80">{e.key}</span>}
                      <span>{e.message}</span>
                    </div>
                  ))}
                </div>
                <p className="mt-2 text-xs text-subtle">Fix these strings in the editor, or turn on “Export untranslated strings as source”.</p>
              </div>
            )}

            {warningsShown.length > 0 && (
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-warning">Warnings ({warningsShown.length})</p>
                <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1 scrollbar-thin">
                  {warningsShown.slice(0, 60).map((w, i) => (
                    <div key={i} className="flex flex-wrap items-start gap-x-2 gap-y-0.5 rounded-md border border-warning/25 bg-warning/5 px-2.5 py-1.5 text-[12px] leading-relaxed text-warning">
                      {w.language && <span className="font-semibold">{languageName(w.language)}</span>}
                      {w.filename && <span className="text-foreground">{w.filename}</span>}
                      {w.key && <span className="font-mono text-[11px] opacity-80">{w.key}</span>}
                      <span>{w.message}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {plan && plan.ok && errorsShown.length === 0 && warningsShown.length === 0 && (
              <div className="rounded-lg border border-success/25 bg-success/5 px-4 py-3 text-[13px] text-success">
                All selected strings are translated, placeholders and tags match the source.
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="p-4">
          <p className="text-[13px] font-medium">What export keeps</p>
          <ul className="mt-2 grid gap-1.5 text-[12.5px] text-muted sm:grid-cols-2">
            <li>• Original keys and nested structure</li>
            <li>• Non-translatable metadata and IDs</li>
            <li>• Comments, notes, attributes and columns</li>
            <li>• Placeholders and formatting tags</li>
            <li>• Original format and file name</li>
            <li>• Non-ASCII text (UTF-8, no escaping)</li>
          </ul>
        </Card>
      </div>
    </div>
  );
}

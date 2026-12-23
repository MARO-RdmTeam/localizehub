"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  BookOpen,
  Bot,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Copy,
  History,
  Languages,
  Search,
  Sparkles,
  TriangleAlert,
  Wand2,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { Badge, EmptyState, Progress, Spinner } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { languageName } from "@/lib/languages";
import type { Job, Project, StringDetail, StringItem, StringsResponse, UploadedFile } from "@/lib/types";
import { cn, formatNumber, SEVERITY_META, STATUS_META, STATUS_ORDER, timeAgo, type TranslationStatus } from "@/lib/utils";

const PAGE_SIZE = 200;

type SaveState = "idle" | "saving" | "saved" | "error";
type AiSuggestion = { text: string; provider: string; warnings: string[] };

export default function EditorPage() {
  const params = useParams<{ id: string }>();
  const projectId = params.id;
  const { workspace } = useAuth();
  const { toast } = useToast();

  const [project, setProject] = useState<Project | null>(null);
  const [files, setFiles] = useState<UploadedFile[]>([]);
  const [lang, setLang] = useState<string>("");
  const [fileId, setFileId] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<StringsResponse | null>(null);
  const [listLoading, setListLoading] = useState(false);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<StringDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [draft, setDraft] = useState("");
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const draftRef = useRef("");
  const detailRef = useRef<StringDetail | null>(null);
  detailRef.current = detail;
  draftRef.current = draft;

  const [checked, setChecked] = useState<Set<string>>(new Set());
  const [job, setJob] = useState<Job | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [suggestion, setSuggestion] = useState<AiSuggestion | null>(null);
  const [startingJob, setStartingJob] = useState(false);

  const listRef = useRef<HTMLDivElement>(null);
  const requestSeq = useRef(0);
  const initialised = useRef(false);
  const initialString = useRef<string | null>(null);

  const canEdit = ["owner", "admin", "translator", "reviewer"].includes(project?.role ?? "");
  const canApprove = detail?.can_approve ?? false;
  const targets = useMemo(() => (project?.languages ?? []).filter((l) => !l.is_source), [project]);
  const isRtl = detail?.direction.target_is_rtl ?? false;

  // ------------------------------------------------ initial load
  useEffect(() => {
    let alive = true;
    Promise.all([api<Project>(`/api/projects/${projectId}`), api<UploadedFile[]>(`/api/projects/${projectId}/files`)])
      .then(([p, f]) => {
        if (!alive) return;
        setProject(p);
        setFiles(f);
        const q = new URLSearchParams(window.location.search);
        const targetCodes = p.languages.filter((l) => !l.is_source).map((l) => l.code);
        const qLang = q.get("lang");
        const qStatus = q.get("status");
        const qFile = q.get("file");
        setLang(qLang && targetCodes.includes(qLang) ? qLang : targetCodes.sort()[0] ?? "");
        if (qStatus && [...STATUS_ORDER, "all"].includes(qStatus)) setStatusFilter(qStatus);
        if (qFile && f.some((x) => x.id === qFile)) setFileId(qFile);
        const qString = q.get("string");
        if (qString) initialString.current = qString;
        initialised.current = true;
      })
      .catch((err) => toast({ title: "Could not load project", description: errorMessage(err), variant: "error" }));
    return () => {
      alive = false;
    };
  }, [projectId, toast]);

  // debounce search
  useEffect(() => {
    const t = setTimeout(() => setSearch(searchInput.trim()), 350);
    return () => clearTimeout(t);
  }, [searchInput]);

  // ------------------------------------------------ list loader
  const fetchStrings = useCallback(
    async (targetPage: number, silent = false): Promise<StringsResponse | null> => {
      if (!lang) return null;
      const seq = ++requestSeq.current;
      if (!silent) setListLoading(true);
      try {
        const qs = new URLSearchParams({ language_code: lang, page: String(targetPage), page_size: String(PAGE_SIZE) });
        if (fileId) qs.set("file_id", fileId);
        if (statusFilter !== "all") qs.set("status", statusFilter);
        if (search) qs.set("search", search);
        const res = await api<StringsResponse>(`/api/projects/${projectId}/strings?${qs.toString()}`);
        if (seq !== requestSeq.current) return null;
        setData(res);
        setPage(targetPage);
        return res;
      } catch (err) {
        if (seq === requestSeq.current) toast({ title: "Could not load strings", description: errorMessage(err), variant: "error" });
        return null;
      } finally {
        if (seq === requestSeq.current) setListLoading(false);
      }
    },
    [lang, fileId, statusFilter, search, projectId, toast],
  );

  useEffect(() => {
    if (!initialised.current || !lang) return;
    setChecked(new Set());
    setSelectedId(null);
    setDetail(null);
    setSuggestion(null);
    setSaveState("idle");
    let alive = true;
    fetchStrings(1).then((res) => {
      if (!alive || !res?.items.length) return;
      const wanted = initialString.current;
      initialString.current = null;
      if (wanted && res.items.some((i) => i.id === wanted)) {
        setSelectedId(wanted);
      } else {
        setSelectedId(res.items[0].id);
      }
    });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang, fileId, statusFilter, search]);

  // ------------------------------------------------ detail loader
  const loadDetail = useCallback(
    async (stringId: string, keepDraft = false) => {
      if (!lang) return;
      if (!keepDraft) setDetailLoading(true);
      try {
        const d = await api<StringDetail>(`/api/strings/${stringId}?language_code=${encodeURIComponent(lang)}`);
        setDetail(d);
        if (!keepDraft) {
          setDraft(d.translation.text);
          setSaveState("idle");
        }
      } catch (err) {
        toast({ title: "Could not load the string", description: errorMessage(err), variant: "error" });
      } finally {
        setDetailLoading(false);
      }
    },
    [lang, toast],
  );

  useEffect(() => {
    if (!selectedId || !lang) return;
    setSuggestion(null);
    void loadDetail(selectedId);
  }, [selectedId, lang, loadDetail]);

  // ------------------------------------------------ saving
  const persist = useCallback(
    async (nextText: string, nextStatus?: TranslationStatus): Promise<boolean> => {
      const current = detailRef.current;
      if (!current || !lang) return false;
      setSaveState("saving");
      try {
        const res = await api<{ translation: StringDetail["translation"]; live_warnings: StringDetail["live_warnings"] }>(
          `/api/strings/${current.id}/translation`,
          { method: "PATCH", body: { language_code: lang, text: nextText, ...(nextStatus ? { status: nextStatus } : {}) } },
        );
        setDetail((d) => (d && d.id === current.id ? { ...d, translation: res.translation, live_warnings: res.live_warnings } : d));
        setData((prev) =>
          prev ? { ...prev, items: prev.items.map((it) => (it.id === current.id ? { ...it, translation: res.translation } : it)) } : prev,
        );
        setSaveState("saved");
        // Refresh history, QA findings and status counts in the background.
        if (nextStatus) void fetchStrings(page, true);
        api<StringDetail>(`/api/strings/${current.id}?language_code=${encodeURIComponent(lang)}`)
          .then((fresh) => {
            setDetail((d) => (d && d.id === fresh.id ? { ...fresh, translation: fresh.translation, live_warnings: fresh.live_warnings } : d));
          })
          .catch(() => undefined);
        return true;
      } catch (err) {
        setSaveState("error");
        toast({ title: "Could not save", description: errorMessage(err), variant: "error" });
        return false;
      }
    },
    [lang, page, fetchStrings, toast],
  );

  // Autosave (debounced) when the draft differs from the saved text.
  useEffect(() => {
    if (!detail || !canEdit) return;
    if (draft === detail.translation.text) return;
    const currentId = detail.id;
    const timer = setTimeout(() => {
      const current = detailRef.current;
      if (current && current.id === currentId && draftRef.current !== current.translation.text) {
        void persist(draftRef.current);
      }
    }, 800);
    return () => clearTimeout(timer);
  }, [draft, detail, canEdit, persist]);

  const flush = useCallback(async () => {
    const current = detailRef.current;
    if (current && draftRef.current !== current.translation.text) {
      return persist(draftRef.current);
    }
    return true;
  }, [persist]);

  const items = data?.items ?? [];

  const selectString = useCallback(
    async (id: string) => {
      if (id === selectedId) return;
      await flush();
      setSelectedId(id);
    },
    [selectedId, flush],
  );

  const currentIndex = items.findIndex((i) => i.id === selectedId);
  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  const goNext = useCallback(async () => {
    if (!items.length) return;
    if (currentIndex >= 0 && currentIndex < items.length - 1) {
      await selectString(items[currentIndex + 1].id);
      return;
    }
    if (page < totalPages) {
      const ok = await flush();
      if (!ok) return;
      const res = await fetchStrings(page + 1);
      if (res?.items[0]) {
        setSelectedId(null);
        setTimeout(() => setSelectedId(res.items[0].id), 0);
      }
    }
  }, [items, currentIndex, page, totalPages, selectString, fetchStrings, flush]);

  const goPrev = useCallback(async () => {
    if (!items.length) return;
    if (currentIndex > 0) {
      await selectString(items[currentIndex - 1].id);
      return;
    }
    if (page > 1) {
      await flush();
      const res = await fetchStrings(page - 1);
      const last = res?.items[res.items.length - 1];
      if (last) {
        setSelectedId(null);
        setTimeout(() => setSelectedId(last.id), 0);
      }
    }
  }, [items, currentIndex, page, selectString, fetchStrings, flush]);

  // Keyboard shortcuts
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === "s") {
        e.preventDefault();
        void flush();
        return;
      }
      if (!e.altKey || !detailRef.current) return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        void goNext();
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        void goPrev();
      } else if (e.key.toLowerCase() === "a" && canApprove) {
        e.preventDefault();
        void persist(draftRef.current, "approved");
      } else if (e.key.toLowerCase() === "r" && canEdit) {
        e.preventDefault();
        void persist(draftRef.current, "needs_changes");
      } else if (e.key.toLowerCase() === "i" && canEdit) {
        e.preventDefault();
        void persist(draftRef.current, "in_review");
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [flush, goNext, goPrev, persist, canApprove, canEdit]);

  // ------------------------------------------------ AI jobs
  const pollJob = useCallback(
    (jobId: string) => {
      const timer = setInterval(async () => {
        try {
          const j = await api<Job>(`/api/jobs/${jobId}`);
          setJob(j);
          if (j.status === "done" || j.status === "failed" || j.status === "cancelled") {
            clearInterval(timer);
            if (j.status === "done") {
              toast({ title: "AI translation finished", description: `${j.done} draft(s) saved${j.failed ? `, ${j.failed} rejected by placeholder validation` : ""}.`, variant: j.failed ? "default" : "success" });
            } else if (j.status === "failed") {
              toast({ title: "AI translation failed", description: j.error ?? "Provider error", variant: "error" });
            }
            void fetchStrings(page, true);
            if (detailRef.current) void loadDetail(detailRef.current.id, true);
            setTimeout(() => setJob(null), 2500);
          }
        } catch {
          clearInterval(timer);
          setJob(null);
        }
      }, 1200);
      return () => clearInterval(timer);
    },
    [fetchStrings, loadDetail, page, toast],
  );

  useEffect(() => {
    return () => undefined;
  }, []);

  async function startJob(body: Record<string, unknown>) {
    setStartingJob(true);
    try {
      const j = await api<Job>(`/api/projects/${projectId}/ai/translate`, { method: "POST", body: { language_code: lang, ...body } });
      setJob(j);
      toast({ title: "AI translation started", description: j.note ?? `${j.total} string(s) queued.`, variant: "default" });
      pollJob(j.id);
    } catch (err) {
      toast({ title: "Could not start AI translation", description: errorMessage(err), variant: "error" });
    } finally {
      setStartingJob(false);
    }
  }

  async function suggest() {
    if (!detail) return;
    setAiBusy(true);
    try {
      const res = await api<AiSuggestion>(`/api/projects/${projectId}/ai/suggest`, {
        method: "POST",
        body: { string_id: detail.id, language_code: lang },
      });
      setSuggestion(res);
    } catch (err) {
      toast({ title: "AI suggestion failed", description: errorMessage(err), variant: "error" });
    } finally {
      setAiBusy(false);
    }
  }

  // ------------------------------------------------ bulk actions
  function toggleChecked(id: string) {
    setChecked((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleAll() {
    setChecked((prev) => {
      if (items.every((i) => prev.has(i.id))) return new Set();
      return new Set(items.map((i) => i.id));
    });
  }

  async function bulk(action: "approve" | "needs_changes" | "in_review" | "untranslated") {
    if (!checked.size) return;
    try {
      const res = await api<{ updated: number; skipped: number }>("/api/strings/bulk", {
        method: "POST",
        body: { string_ids: Array.from(checked), language_code: lang, action },
      });
      const label = { approve: "Approved", needs_changes: "Marked as needs changes", in_review: "Moved to in review", untranslated: "Cleared" }[action];
      toast({ title: `${label} ${res.updated} string(s)`, description: res.skipped ? `${res.skipped} skipped (no translation or no change).` : undefined, variant: "success" });
      setChecked(new Set());
      await fetchStrings(page, true);
      if (detailRef.current) await loadDetail(detailRef.current.id, true);
    } catch (err) {
      toast({ title: "Bulk action failed", description: errorMessage(err), variant: "error" });
    }
  }

  // ------------------------------------------------ virtualized list
  const virtualizer = useVirtualizer({
    count: items.length,
    getScrollElement: () => listRef.current,
    estimateSize: () => 74,
    overscan: 8,
  });

  if (!project) {
    return <div className="flex items-center gap-2 py-16 text-sm text-muted"><Spinner /> Loading editor…</div>;
  }

  if (targets.length === 0) {
    return (
      <EmptyState
        icon={<Languages className="size-5" />}
        title="Add a target language first"
        description="The editor needs at least one target language. Add one in the Settings tab of this project."
      />
    );
  }

  const projectBase = `/projects/${projectId}`;
  const activeCounts = data?.status_counts ?? {};
  const draftDirty = !!detail && draft !== detail.translation.text;

  return (
    <div className="space-y-3">
      {/* Top bar */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-2">
          <span className="text-xs text-subtle">Language</span>
          <Select value={lang} onChange={(e) => setLang(e.target.value)} className="h-8 w-44 text-xs">
            {targets.map((l) => <option key={l.code} value={l.code}>{languageName(l.code)} ({l.code})</option>)}
          </Select>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-subtle">File</span>
          <Select value={fileId} onChange={(e) => setFileId(e.target.value)} className="h-8 w-44 text-xs">
            <option value="">All files</option>
            {files.map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
          </Select>
        </div>
        <div className="relative ml-auto w-full sm:w-56">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-subtle" />
          <Input value={searchInput} onChange={(e) => setSearchInput(e.target.value)} placeholder="Search key, source, translation…" className="h-8 pl-8 text-xs" />
        </div>
        {data && (
          <span className="hidden text-[11px] text-subtle md:inline">
            {formatNumber(data.total)} string{data.total === 1 ? "" : "s"}
          </span>
        )}
      </div>

      {job && (
        <div className="rounded-lg border border-accent/30 bg-accent-soft/70 px-3.5 py-2.5">
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="flex items-center gap-2 font-medium text-accent">
              <Spinner className="size-3.5" /> AI translation: {job.status} · {job.done}/{job.total} done{job.failed ? ` · ${job.failed} failed` : ""}
            </span>
            {job.status === "running" || job.status === "queued" ? (
              <button onClick={() => api<Job>(`/api/jobs/${job.id}/cancel`, { method: "POST" }).then((j) => setJob(j)).catch(() => undefined)} className="text-accent underline">Cancel</button>
            ) : null}
          </div>
          <Progress value={job.total ? (job.done / job.total) * 100 : 0} tone="accent" className="mt-2" />
          {job.error && <p className="mt-1.5 text-[11.5px] text-danger">{job.error}</p>}
        </div>
      )}

      {files.length === 0 ? (
        <EmptyState
          icon={<Languages className="size-5" />}
          title="No files imported yet"
          description="Import a localization file to start translating strings."
          action={<a href={`${projectBase}/files`}><Button>Go to Files</Button></a>}
        />
      ) : (
        <div className="grid gap-3 xl:grid-cols-[220px_minmax(0,1fr)_300px]">
          {/* LEFT PANEL */}
          <div className="space-y-3">
            <div className="rounded-xl border border-border bg-card p-2">
              <p className="px-2 pb-1.5 pt-1 text-[10px] font-semibold uppercase tracking-wider text-subtle">Status</p>
              <button
                onClick={() => setStatusFilter("all")}
                className={cn("flex w-full items-center justify-between rounded-md px-2 py-1.5 text-[12.5px] transition-colors", statusFilter === "all" ? "bg-primary-soft text-[#e0d6ff]" : "text-muted hover:bg-elevated hover:text-foreground")}
              >
                <span>All strings</span><span className="text-[11px] tabular-nums text-subtle">{activeCounts.all ?? 0}</span>
              </button>
              {STATUS_ORDER.map((s) => (
                <button
                  key={s}
                  onClick={() => setStatusFilter(s)}
                  className={cn("flex w-full items-center justify-between rounded-md px-2 py-1.5 text-[12.5px] transition-colors", statusFilter === s ? "bg-primary-soft text-[#e0d6ff]" : "text-muted hover:bg-elevated hover:text-foreground")}
                >
                  <span className="flex items-center gap-2"><span className={cn("size-1.5 rounded-full", STATUS_META[s].dot)} /> {STATUS_META[s].label}</span>
                  <span className="text-[11px] tabular-nums text-subtle">{activeCounts[s] ?? 0}</span>
                </button>
              ))}
            </div>

            <div className="rounded-xl border border-border bg-card p-3">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-subtle">AI batch translation</p>
              <p className="mt-1.5 text-[11.5px] leading-relaxed text-muted">
                Uses your configured provider. Placeholders and locked glossary terms are protected.
              </p>
              <Button size="sm" className="mt-2.5 w-full" disabled={startingJob || !!job || !canEdit} onClick={() => startJob({ scope: "untranslated" })}>
                <Wand2 className="size-3.5" /> Translate untranslated
              </Button>
              {fileId && (
                <Button size="sm" variant="secondary" className="mt-1.5 w-full" disabled={startingJob || !!job || !canEdit} onClick={() => startJob({ scope: "file", file_id: fileId })}>
                  Translate this file
                </Button>
              )}
              <button onClick={() => startJob({ scope: "project" })} disabled={startingJob || !!job || !canEdit} className="mt-1.5 w-full text-center text-[11px] text-[#a78bfa] hover:underline disabled:opacity-40">
                Translate whole project
              </button>
            </div>

            <div className="hidden rounded-xl border border-border bg-card p-3 text-[11px] leading-relaxed text-subtle xl:block">
              <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-subtle">Shortcuts</p>
              <p><kbd className="rounded bg-elevated px-1 font-mono">Ctrl/⌘ S</kbd> save</p>
              <p><kbd className="rounded bg-elevated px-1 font-mono">Alt ↑ / ↓</kbd> previous / next</p>
              <p><kbd className="rounded bg-elevated px-1 font-mono">Alt A</kbd> approve</p>
              <p><kbd className="rounded bg-elevated px-1 font-mono">Alt R</kbd> needs changes</p>
              <p><kbd className="rounded bg-elevated px-1 font-mono">Alt I</kbd> in review</p>
            </div>
          </div>

          {/* MAIN PANEL */}
          <div className="min-w-0 space-y-3">
            {checked.size > 0 && (
              <div className="flex flex-wrap items-center gap-2 rounded-lg border border-primary/40 bg-primary-soft/70 px-3 py-2">
                <span className="text-xs font-medium text-[#e0d6ff]">{checked.size} selected</span>
                <div className="ml-auto flex flex-wrap gap-1.5">
                  {canApprove && <Button size="sm" variant="success" onClick={() => bulk("approve")}><CheckCircle2 className="size-3.5" /> Approve</Button>}
                  <Button size="sm" variant="secondary" onClick={() => bulk("in_review")}>In review</Button>
                  <Button size="sm" variant="secondary" onClick={() => bulk("needs_changes")}>Needs changes</Button>
                  <Button size="sm" variant="secondary" onClick={() => bulk("untranslated")}>Clear translation</Button>
                  <Button size="sm" variant="ghost" disabled={startingJob || !!job || !canEdit} onClick={() => startJob({ scope: "selected", string_ids: Array.from(checked) })}>
                    <Wand2 className="size-3.5" /> AI translate
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setChecked(new Set())}><X className="size-3.5" /></Button>
                </div>
              </div>
            )}

            {/* Editor card */}
            <Card className="p-4">
              {!selectedId || (!detail && !detailLoading) ? (
                <p className="py-8 text-center text-sm text-muted">Select a string from the list to edit its translation.</p>
              ) : detailLoading && !detail ? (
                <div className="flex items-center gap-2 py-8 text-sm text-muted"><Spinner /> Loading string…</div>
              ) : detail ? (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="truncate font-mono text-[11.5px] text-muted">{detail.key}</span>
                      {detail.file_name && <Badge variant="outline">{detail.file_name}</Badge>}
                      {detail.is_duplicate && <Badge variant="warning">duplicate source</Badge>}
                      {detail.translation.origin === "ai" && detail.translation.ai_provider && <Badge variant="accent"><Bot className="size-3" /> {detail.translation.ai_provider}</Badge>}
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-[11px] text-subtle">
                        {saveState === "saving" ? "Saving…" : saveState === "saved" ? "Saved" : saveState === "error" ? "Save failed" : draftDirty ? "Unsaved changes" : ""}
                      </span>
                      <span className={cn("inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium", STATUS_META[detail.translation.status].badge)}>
                        <span className={cn("size-1.5 rounded-full", STATUS_META[detail.translation.status].dot)} />
                        {STATUS_META[detail.translation.status].label}
                      </span>
                    </div>
                  </div>

                  <div className="mt-3.5">
                    <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-subtle">Source · {languageName(project.source_language)}</p>
                    <div dir="auto" className="rounded-lg border border-border bg-surface px-3 py-2.5 text-[14px] leading-relaxed text-foreground">
                      {detail.source_text}
                    </div>
                    {detail.context && <p className="mt-1.5 text-xs leading-relaxed text-muted"><span className="text-subtle">Context:</span> {detail.context}</p>}
                    {detail.comment && <p className="mt-1 text-xs leading-relaxed text-muted"><span className="text-subtle">Comment:</span> {detail.comment}</p>}
                  </div>

                  <div className="mt-3.5">
                    <div className="mb-1 flex items-center justify-between">
                      <p className="text-[10px] font-semibold uppercase tracking-wider text-subtle">Translation · {languageName(lang)}</p>
                      {isRtl && <span className="text-[10px] text-accent">RTL · {languageName(lang)}</span>}
                    </div>
                    <Textarea
                      key={detail.id}
                      value={draft}
                      onChange={(e) => {
                        setDraft(e.target.value);
                        if (saveState === "saved" || saveState === "error") setSaveState("idle");
                      }}
                      dir={isRtl ? "rtl" : "ltr"}
                      lang={lang}
                      readOnly={!canEdit}
                      rows={4}
                      spellCheck={false}
                      placeholder="Write the translation here…"
                      className={cn("min-h-[104px] text-[15px] leading-relaxed", isRtl && "font-arabic text-[17px] leading-loose", !canEdit && "opacity-80")}
                    />
                    {isRtl && (
                      <div className="mt-2 rounded-lg border border-border bg-surface px-3 py-2">
                        <p className="text-[10px] font-semibold uppercase tracking-wider text-subtle">RTL preview</p>
                        <p dir="rtl" lang={lang} className="font-arabic mt-1 text-[18px] leading-loose text-foreground">
                          {draft || <span className="text-subtle">معاينة النص العربي</span>}
                        </p>
                      </div>
                    )}
                  </div>

                  {detail.live_warnings.length > 0 && (
                    <div className="mt-3 space-y-1.5">
                      {detail.live_warnings.map((w, i) => (
                        <div key={i} className={cn("flex items-start gap-2 rounded-md border px-2.5 py-1.5 text-[12px] leading-relaxed", w.severity === "error" ? "border-danger/30 bg-danger-soft text-danger" : "border-warning/30 bg-warning/10 text-warning")}>
                          <TriangleAlert className="mt-0.5 size-3.5 shrink-0" />
                          <span>{w.message}{w.suggestion ? ` — ${w.suggestion}` : ""}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="mt-3.5 flex flex-wrap items-center gap-2">
                    <Button size="sm" variant="default" disabled={!canEdit} onClick={() => persist(draft, "in_review")}>
                      <Clock className="size-3.5" /> In review
                    </Button>
                    <Button size="sm" variant="success" disabled={!canApprove || !draft.trim()} onClick={() => persist(draft, "approved")}>
                      <CheckCircle2 className="size-3.5" /> Approve
                    </Button>
                    <Button size="sm" variant="danger" disabled={!canEdit} onClick={() => persist(draft, "needs_changes")}>
                      Needs changes
                    </Button>
                    <Button size="sm" variant="secondary" disabled={!canEdit} onClick={flush}>
                      Save now
                    </Button>
                    <Button size="sm" variant="accent" disabled={!canEdit || aiBusy} onClick={suggest}>
                      {aiBusy ? <Spinner className="size-3.5" /> : <Sparkles className="size-3.5" />} AI suggestion
                    </Button>
                    <div className="ml-auto flex items-center gap-1">
                      <Button size="icon-sm" variant="secondary" onClick={goPrev} disabled={page === 1 && currentIndex <= 0} aria-label="Previous string"><ChevronLeft className="size-4" /></Button>
                      <span className="px-1 text-[11px] tabular-nums text-subtle">{currentIndex >= 0 ? `${currentIndex + 1} / ${items.length}` : "—"}</span>
                      <Button size="icon-sm" variant="secondary" onClick={goNext} disabled={page === totalPages && (currentIndex < 0 || currentIndex >= items.length - 1)} aria-label="Next string"><ChevronRight className="size-4" /></Button>
                    </div>
                  </div>
                  {!canApprove && canEdit && <p className="mt-2 text-[11px] text-subtle">Your role ({project.role}) can edit text but not approve translations.</p>}
                </>
              ) : null}
            </Card>

            {/* Virtualized string list */}
            <div className="overflow-hidden rounded-xl border border-border bg-card">
              <div className="flex items-center gap-2 border-b border-border px-3 py-2">
                <input
                  type="checkbox"
                  aria-label="Select all strings on this page"
                  checked={items.length > 0 && items.every((i) => checked.has(i.id))}
                  onChange={toggleAll}
                  className="size-3.5 accent-[#8b5cf6]"
                />
                <span className="text-[11px] text-subtle">Select page</span>
                <span className="ml-auto text-[11px] text-subtle">
                  Page {page} of {totalPages}
                </span>
                <button onClick={() => fetchStrings(Math.max(1, page - 1))} disabled={page <= 1 || listLoading} className="rounded p-1 text-muted hover:bg-elevated disabled:opacity-30" aria-label="Previous page"><ChevronLeft className="size-3.5" /></button>
                <button onClick={() => fetchStrings(Math.min(totalPages, page + 1))} disabled={page >= totalPages || listLoading} className="rounded p-1 text-muted hover:bg-elevated disabled:opacity-30" aria-label="Next page"><ChevronRight className="size-3.5" /></button>
              </div>
              {listLoading && !data ? (
                <div className="flex items-center justify-center gap-2 py-12 text-sm text-muted"><Spinner /> Loading strings…</div>
              ) : items.length === 0 ? (
                <p className="px-4 py-10 text-center text-sm text-muted">No strings match these filters.</p>
              ) : (
                <div ref={listRef} className="h-[380px] overflow-y-auto scrollbar-thin">
                  <div style={{ height: `${virtualizer.getTotalSize()}px`, position: "relative" }}>
                    {virtualizer.getVirtualItems().map((v) => {
                      const item: StringItem = items[v.index];
                      const st = STATUS_META[item.translation.status];
                      const active = item.id === selectedId;
                      return (
                        <div
                          key={item.id}
                          data-index={v.index}
                          ref={virtualizer.measureElement}
                          style={{ position: "absolute", top: 0, left: 0, width: "100%", transform: `translateY(${v.start}px)` }}
                          className={cn("flex cursor-pointer items-start gap-2.5 border-b border-border/60 px-3 py-2.5 transition-colors", active ? "bg-primary-soft/60" : "hover:bg-elevated/50")}
                          onClick={() => void selectString(item.id)}
                        >
                          <input
                            type="checkbox"
                            checked={checked.has(item.id)}
                            onChange={() => toggleChecked(item.id)}
                            onClick={(e) => e.stopPropagation()}
                            className="mt-1 size-3.5 shrink-0 accent-[#8b5cf6]"
                            aria-label={`Select ${item.key}`}
                          />
                          <span className={cn("mt-1.5 size-1.5 shrink-0 rounded-full", st.dot)} />
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate font-mono text-[10.5px] text-subtle">{item.key}</span>
                              <span className="shrink-0 text-[10px] text-subtle">{st.label}</span>
                            </div>
                            <div className="mt-0.5 grid gap-0.5 sm:grid-cols-2 sm:gap-3">
                              <p dir="auto" className="truncate text-[12.5px] text-muted">{item.source_text}</p>
                              <p dir={isRtl ? "rtl" : "auto"} lang={lang} className={cn("truncate text-[12.5px]", isRtl ? "font-arabic text-right" : "", item.translation.text ? "text-foreground" : "text-subtle italic")}>
                                {item.translation.text || "No translation yet"}
                              </p>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* RIGHT PANEL */}
          <div className="space-y-3">
            {suggestion && (
              <div className="rounded-xl border border-accent/35 bg-card p-3">
                <div className="flex items-center justify-between">
                  <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-accent"><Sparkles className="size-3" /> AI suggestion · {suggestion.provider}</p>
                  <button onClick={() => setSuggestion(null)} className="text-subtle hover:text-foreground" aria-label="Dismiss suggestion"><X className="size-3.5" /></button>
                </div>
                <p dir={isRtl ? "rtl" : "auto"} lang={lang} className={cn("mt-2 rounded-lg border border-border bg-surface px-2.5 py-2 text-[13.5px] leading-relaxed", isRtl && "font-arabic text-right text-[15px] leading-loose")}>
                  {suggestion.text}
                </p>
                {suggestion.warnings.map((w, i) => <p key={i} className="mt-1 text-[11.5px] text-warning">{w}</p>)}
                <Button size="sm" className="mt-2 w-full" disabled={!canEdit} onClick={() => { setDraft(suggestion.text); setSuggestion(null); }}>
                  <Check className="size-3.5" /> Use suggestion
                </Button>
                <p className="mt-1.5 text-[10.5px] text-subtle">The suggestion is not saved until you apply it. Usage is counted in AI characters.</p>
              </div>
            )}

            {detail && (
              <>
                <Card className="p-3">
                  <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-subtle"><BookOpen className="size-3" /> Glossary</p>
                  {detail.glossary_suggestions.length === 0 ? (
                    <p className="mt-2 text-[12px] leading-relaxed text-muted">No glossary terms match this string. <a href={`${projectBase}/glossary`} className="text-[#a78bfa] hover:underline">Manage glossary</a></p>
                  ) : (
                    <div className="mt-2 space-y-1.5">
                      {detail.glossary_suggestions.map((g) => (
                        <div key={g.id} className="flex items-start justify-between gap-2 rounded-md border border-border bg-surface px-2.5 py-1.5 text-[12.5px]">
                          <div className="min-w-0">
                            <p className="truncate text-muted">{g.source_term}</p>
                            {g.notes && <p className="mt-0.5 text-[10.5px] text-subtle">{g.notes}</p>}
                          </div>
                          <div className="flex shrink-0 items-center gap-1.5">
                            <span dir={isRtl ? "rtl" : "auto"} className={cn("text-foreground", isRtl && "font-arabic")}>{g.target_term}</span>
                            {g.locked && <span title="Locked terminology"><Check className="size-3 text-primary" /></span>}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </Card>

                <Card className="p-3">
                  <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-subtle"><TriangleAlert className="size-3" /> QA warnings</p>
                  {detail.qa_findings.length === 0 ? (
                    <p className="mt-2 text-[12px] leading-relaxed text-muted">No QA findings for this string in the latest report. <a href={`${projectBase}/qa?lang=${lang}`} className="text-[#a78bfa] hover:underline">Open QA</a></p>
                  ) : (
                    <div className="mt-2 space-y-1.5">
                      {detail.qa_findings.map((f, i) => (
                        <div key={i} className="rounded-md border border-border bg-surface px-2.5 py-2 text-[12px] leading-relaxed">
                          <span className={cn("mr-1.5 inline-block rounded border px-1 py-px text-[9.5px] font-semibold uppercase", SEVERITY_META[f.severity]?.badge ?? "")}>{f.severity}</span>
                          <span className="text-foreground">{f.message}</span>
                          {f.suggestion && <p className="mt-1 text-[11px] text-muted">{f.suggestion}</p>}
                        </div>
                      ))}
                    </div>
                  )}
                </Card>

                <Card className="p-3">
                  <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-subtle"><History className="size-3" /> History</p>
                  {detail.history.length === 0 ? (
                    <p className="mt-2 text-[12px] text-muted">No history yet.</p>
                  ) : (
                    <div className="mt-2 max-h-64 space-y-2 overflow-y-auto pr-1 scrollbar-thin">
                      {detail.history.map((h) => (
                        <div key={h.id} className="rounded-md border border-border bg-surface px-2.5 py-2">
                          <div className="flex items-center justify-between gap-2 text-[10.5px] text-subtle">
                            <span>{h.changed_by} · {h.origin}</span>
                            <span>{timeAgo(h.created_at)}</span>
                          </div>
                          <p dir={isRtl ? "rtl" : "auto"} className={cn("mt-1 text-[12px] leading-relaxed text-muted", isRtl && "font-arabic text-right")}>
                            {h.text || <span className="italic text-subtle">(empty)</span>}
                          </p>
                          <div className="mt-1 flex items-center gap-1.5">
                            <span className={cn("rounded border px-1 py-px text-[9.5px] font-medium", STATUS_META[h.status as TranslationStatus]?.badge ?? "")}>{STATUS_META[h.status as TranslationStatus]?.label ?? h.status}</span>
                            {h.text && h.text !== detail.translation.text && (
                              <button onClick={() => setDraft(h.text)} disabled={!canEdit} className="ml-auto inline-flex items-center gap-1 text-[10.5px] text-[#a78bfa] hover:underline disabled:opacity-40">
                                <Copy className="size-3" /> Restore
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </Card>

                {detail.direction.fonts.length > 0 && (
                  <Card className="p-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-subtle">Recommended Arabic fonts</p>
                    <ul className="mt-2 space-y-1 text-[11.5px] text-muted">
                      {detail.direction.fonts.map((f) => (
                        <li key={f.name}><span className="text-foreground">{f.name}</span> — {f.use}</li>
                      ))}
                    </ul>
                  </Card>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

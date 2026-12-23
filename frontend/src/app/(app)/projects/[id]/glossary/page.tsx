"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { BookOpen, Download, Lock, Pencil, Plus, Search, Trash2, Unlock, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { Badge, EmptyState, Spinner, Switch } from "@/components/ui/primitives";
import { Table, TableWrap, Td, Th } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";
import { API_URL, api, errorMessage, getToken, saveBlob } from "@/lib/api";
import { languageName } from "@/lib/languages";
import type { GlossaryEntry, Project } from "@/lib/types";
import { cn } from "@/lib/utils";

const CATEGORIES = ["general", "character", "item", "location", "skill", "ui", "quest", "lore", "faction", "other"];

type FormState = {
  source_term: string;
  target_term: string;
  target_language: string;
  description: string;
  context: string;
  category: string;
  notes: string;
  locked: boolean;
};

const EMPTY_FORM: FormState = {
  source_term: "", target_term: "", target_language: "ar", description: "", context: "", category: "general", notes: "", locked: false,
};

export default function GlossaryPage() {
  const params = useParams<{ id: string }>();
  const projectId = params.id;
  const { toast } = useToast();
  const fileRef = useRef<HTMLInputElement>(null);

  const [project, setProject] = useState<Project | null>(null);
  const [entries, setEntries] = useState<GlossaryEntry[] | null>(null);
  const [search, setSearch] = useState("");
  const [langFilter, setLangFilter] = useState("");
  const [dialog, setDialog] = useState<{ mode: "add" } | { mode: "edit"; entry: GlossaryEntry } | null>(null);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [busy, setBusy] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<GlossaryEntry | null>(null);
  const [importTarget, setImportTarget] = useState("");

  const targets = useMemo(() => (project?.languages ?? []).filter((l) => !l.is_source), [project]);
  const glossaryEnabled = project?.limits?.glossary ?? false;

  const load = useCallback(async () => {
    try {
      const p = await api<Project>(`/api/projects/${projectId}`);
      setProject(p);
      const targetLangs = p.languages.filter((l) => !l.is_source).map((l) => l.code);
      if (!langFilter && targetLangs.length) setLangFilter(targetLangs.sort()[0]);
    } catch (err) {
      toast({ title: "Could not load project", description: errorMessage(err), variant: "error" });
    }
  }, [projectId, toast, langFilter]);

  const loadEntries = useCallback(async () => {
    try {
      const qs = new URLSearchParams();
      if (langFilter) qs.set("target_language", langFilter);
      if (search.trim()) qs.set("search", search.trim());
      const list = await api<GlossaryEntry[]>(`/api/projects/${projectId}/glossary?${qs.toString()}`);
      setEntries(list);
    } catch (err) {
      toast({ title: "Could not load glossary", description: errorMessage(err), variant: "error" });
    }
  }, [projectId, langFilter, search, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!project || !langFilter) return;
    void loadEntries();
  }, [project, langFilter, loadEntries]);

  function openAdd() {
    setForm({ ...EMPTY_FORM, target_language: langFilter || targets[0]?.code || "ar" });
    setDialog({ mode: "add" });
  }

  function openEdit(entry: GlossaryEntry) {
    setForm({
      source_term: entry.source_term,
      target_term: entry.target_term,
      target_language: entry.target_language,
      description: entry.description,
      context: entry.context,
      category: entry.category,
      notes: entry.notes,
      locked: entry.locked,
    });
    setDialog({ mode: "edit", entry });
  }

  async function saveEntry() {
    if (!form.source_term.trim() || !form.target_term.trim()) {
      toast({ title: "Source term and target term are required", variant: "error" });
      return;
    }
    setBusy(true);
    try {
      if (dialog?.mode === "add") {
        await api(`/api/projects/${projectId}/glossary`, { method: "POST", body: form });
        toast({ title: "Glossary term added", variant: "success" });
      } else if (dialog?.mode === "edit") {
        await api(`/api/glossary/${dialog.entry.id}`, { method: "PATCH", body: form });
        toast({ title: "Glossary term updated", variant: "success" });
      }
      setDialog(null);
      await loadEntries();
    } catch (err) {
      toast({ title: "Could not save the term", description: errorMessage(err), variant: "error" });
    } finally {
      setBusy(false);
    }
  }

  async function toggleLock(entry: GlossaryEntry) {
    try {
      await api(`/api/glossary/${entry.id}`, { method: "PATCH", body: { locked: !entry.locked } });
      setEntries((prev) => (prev ? prev.map((e) => (e.id === entry.id ? { ...e, locked: !entry.locked } : e)) : prev));
    } catch (err) {
      toast({ title: "Could not update the term", description: errorMessage(err), variant: "error" });
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    setBusy(true);
    try {
      await api(`/api/glossary/${deleteTarget.id}`, { method: "DELETE" });
      toast({ title: "Glossary term deleted", variant: "success" });
      setDeleteTarget(null);
      await loadEntries();
    } catch (err) {
      toast({ title: "Could not delete the term", description: errorMessage(err), variant: "error" });
    } finally {
      setBusy(false);
    }
  }

  async function handleImport(file: File) {
    const form = new FormData();
    form.append("file", file, file.name);
    const qs = importTarget ? `?target_language=${encodeURIComponent(importTarget)}` : "";
    try {
      const token = getToken();
      const resp = await fetch(`${API_URL}/api/projects/${projectId}/glossary/import${qs}`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : undefined,
        body: form,
      });
      const data = await resp.json().catch(() => null);
      if (!resp.ok) {
        const detail = data?.detail;
        throw new Error(typeof detail === "string" ? detail : detail?.message || "Import failed");
      }
      toast({
        title: `Imported ${data.imported} term(s)`,
        description: data.skipped ? `${data.skipped} skipped. ${data.errors?.slice(0, 2).join(" · ") ?? ""}` : undefined,
        variant: data.imported > 0 ? "success" : "default",
      });
      await loadEntries();
    } catch (err) {
      toast({ title: "Could not import glossary", description: errorMessage(err), variant: "error" });
    }
  }

  async function downloadExport(format: "csv" | "json") {
    try {
      const token = getToken();
      const qs = new URLSearchParams({ format });
      if (langFilter) qs.set("target_language", langFilter);
      const resp = await fetch(`${API_URL}/api/projects/${projectId}/glossary/export?${qs.toString()}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      });
      if (!resp.ok) throw new Error("Export failed");
      const blob = await resp.blob();
      saveBlob(blob, `${project?.name ?? "project"}-glossary.${format}`);
    } catch (err) {
      toast({ title: "Export failed", description: errorMessage(err), variant: "error" });
    }
  }

  return (
    <div className="space-y-5">
      {project && !glossaryEnabled && (
        <div className="flex flex-col gap-2 rounded-xl border border-warning/30 bg-warning/10 px-4 py-3 text-[13px] text-warning sm:flex-row sm:items-center sm:justify-between">
          <span>The glossary is available on the Indie and Studio plans. Your current plan is {project.limits?.name ?? "Free"}.</span>
          <Link href="/settings"><Button size="sm" variant="secondary">View plans</Button></Link>
        </div>
      )}

      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle>Terminology glossary</CardTitle>
            <p className="mt-1 text-[13px] text-muted">Locked terms are replaced during AI translation and checked by QA. Unlocked terms are given to the AI as hints.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => fileRef.current?.click()}><Upload className="size-3.5" /> Import</Button>
            <Button variant="secondary" size="sm" onClick={() => downloadExport("csv")} disabled={!entries?.length}><Download className="size-3.5" /> CSV</Button>
            <Button variant="secondary" size="sm" onClick={() => downloadExport("json")} disabled={!entries?.length}><Download className="size-3.5" /> JSON</Button>
            <Button size="sm" onClick={openAdd} disabled={!glossaryEnabled || targets.length === 0}><Plus className="size-3.5" /> Add term</Button>
          </div>
        </CardHeader>
        <CardContent>
          <input
            ref={fileRef}
            type="file"
            accept=".csv,.json"
            className="hidden"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) void handleImport(f); e.target.value = ""; }}
          />
          <div className="mb-4 grid gap-2 sm:grid-cols-[160px_1fr_180px]">
            <Select value={langFilter} onChange={(e) => setLangFilter(e.target.value)} aria-label="Filter by target language">
              {targets.map((l) => <option key={l.code} value={l.code}>{languageName(l.code)}</option>)}
            </Select>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-subtle" />
              <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search terms, translations, descriptions…" className="pl-8" />
            </div>
            <Select value={importTarget} onChange={(e) => setImportTarget(e.target.value)} aria-label="Default language for imports without a language column">
              <option value="">Import default: first language</option>
              {targets.map((l) => <option key={l.code} value={l.code}>Import default: {languageName(l.code)}</option>)}
            </Select>
          </div>
          <p className="mb-3 text-xs text-subtle">
            Import CSV columns: <code className="rounded bg-elevated px-1 font-mono">source_term,target_term,target_language,description,context,category,notes,locked</code> (or a JSON array with the same fields).
          </p>

          {!entries ? (
            <div className="h-40 animate-pulse rounded-lg border border-border bg-surface" />
          ) : entries.length === 0 ? (
            <EmptyState
              icon={<BookOpen className="size-5" />}
              title="No glossary terms yet"
              description={glossaryEnabled ? "Add character names, items, skills and UI terms so every translator and every AI draft uses the same wording." : "Upgrade to Indie or Studio to use the glossary."}
              action={glossaryEnabled ? <Button onClick={openAdd}><Plus className="size-4" /> Add term</Button> : undefined}
            />
          ) : (
            <TableWrap>
              <Table>
                <thead>
                  <tr>
                    <Th>Source term</Th>
                    <Th>Translation</Th>
                    <Th>Category</Th>
                    <Th>Notes</Th>
                    <Th>Locked</Th>
                    <Th className="text-right">Actions</Th>
                  </tr>
                </thead>
                <tbody>
                  {entries.map((g) => (
                    <tr key={g.id} className="hover:bg-elevated/40">
                      <Td>
                        <p className="font-medium">{g.source_term}</p>
                        {g.description && <p className="mt-0.5 text-xs text-subtle">{g.description}</p>}
                      </Td>
                      <Td>
                        <span dir="auto" className={cn("text-foreground", g.target_language.startsWith("ar") && "font-arabic text-[15px]")}>{g.target_term}</span>
                        <Badge variant="outline" className="ml-2">{languageName(g.target_language)}</Badge>
                      </Td>
                      <Td><Badge variant="default">{g.category}</Badge></Td>
                      <Td className="max-w-[220px] truncate text-xs text-muted" title={g.notes}>{g.context || g.notes || "—"}</Td>
                      <Td>
                        <div className="flex items-center gap-1.5">
                          <Switch checked={g.locked} onCheckedChange={() => toggleLock(g)} disabled={!glossaryEnabled} label={`Lock ${g.source_term}`} />
                          {g.locked ? <Lock className="size-3 text-primary" /> : <Unlock className="size-3 text-subtle" />}
                        </div>
                      </Td>
                      <Td className="text-right">
                        <div className="inline-flex items-center gap-1">
                          <button onClick={() => openEdit(g)} disabled={!glossaryEnabled} className="rounded-md p-1.5 text-muted hover:bg-elevated hover:text-foreground disabled:opacity-40" aria-label={`Edit ${g.source_term}`}>
                            <Pencil className="size-3.5" />
                          </button>
                          <button onClick={() => setDeleteTarget(g)} disabled={!glossaryEnabled} className="rounded-md p-1.5 text-muted hover:bg-danger-soft hover:text-danger disabled:opacity-40" aria-label={`Delete ${g.source_term}`}>
                            <Trash2 className="size-3.5" />
                          </button>
                        </div>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </TableWrap>
          )}
        </CardContent>
      </Card>

      <Dialog
        open={!!dialog}
        onClose={() => setDialog(null)}
        title={dialog?.mode === "edit" ? "Edit glossary term" : "Add glossary term"}
        description="Locked terms must appear in translations exactly as written here. QA reports a warning when they are missing."
        footer={
          <>
            <Button variant="ghost" onClick={() => setDialog(null)}>Cancel</Button>
            <Button onClick={saveEntry} disabled={busy}>{busy ? <Spinner /> : null} {dialog?.mode === "edit" ? "Save term" : "Add term"}</Button>
          </>
        }
      >
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="g-source">Source term</Label>
              <Input id="g-source" value={form.source_term} onChange={(e) => setForm({ ...form, source_term: e.target.value })} maxLength={300} placeholder="Iron Sword" />
            </div>
            <div>
              <Label htmlFor="g-target">Translation</Label>
              <Input id="g-target" dir={form.target_language.startsWith("ar") ? "rtl" : "ltr"} value={form.target_term} onChange={(e) => setForm({ ...form, target_term: e.target.value })} maxLength={300} placeholder="سيف حديدي" className={form.target_language.startsWith("ar") ? "font-arabic text-right" : ""} />
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="g-lang">Target language</Label>
              <Select id="g-lang" value={form.target_language} onChange={(e) => setForm({ ...form, target_language: e.target.value })} disabled={dialog?.mode === "edit"}>
                {targets.map((l) => <option key={l.code} value={l.code}>{languageName(l.code)} ({l.code})</option>)}
              </Select>
            </div>
            <div>
              <Label htmlFor="g-category">Category</Label>
              <Select id="g-category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
            </div>
          </div>
          <div>
            <Label htmlFor="g-desc">Description (optional)</Label>
            <Input id="g-desc" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="A basic weapon sold by the village blacksmith" maxLength={500} />
          </div>
          <div>
            <Label htmlFor="g-context">Context (optional)</Label>
            <Input id="g-context" value={form.context} onChange={(e) => setForm({ ...form, context: e.target.value })} placeholder="Item name in the inventory and shop" maxLength={500} />
          </div>
          <div>
            <Label htmlFor="g-notes">Notes for translators (optional)</Label>
            <Textarea id="g-notes" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} rows={2} className="min-h-16" maxLength={1000} placeholder="Use the short form in UI buttons." />
          </div>
          <div className="flex items-center justify-between rounded-lg border border-border bg-surface px-3.5 py-3">
            <div>
              <p className="text-[13px] font-medium text-foreground">Locked terminology</p>
              <p className="mt-0.5 text-xs text-muted">Enforce this translation in AI drafts and flag missing usage in QA.</p>
            </div>
            <Switch checked={form.locked} onCheckedChange={(v) => setForm({ ...form, locked: v })} label="Locked terminology" />
          </div>
        </div>
      </Dialog>

      <Dialog
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        title="Delete glossary term?"
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleteTarget(null)}>Cancel</Button>
            <Button variant="danger" onClick={confirmDelete} disabled={busy}>Delete term</Button>
          </>
        }
      >
        <p className="text-[13px] text-muted">
          Delete <span className="font-medium text-foreground">{deleteTarget?.source_term}</span> → <span dir="auto" className="font-medium text-foreground">{deleteTarget?.target_term}</span> ({deleteTarget && languageName(deleteTarget.target_language)})?
        </p>
      </Dialog>
    </div>
  );
}

"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Globe2, Plus, Save, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { Badge, Spinner } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { FORMALITY_OPTIONS, LANGUAGES, TONE_OPTIONS, isRtlLanguage, languageLabel, languageName } from "@/lib/languages";
import type { Project, ProjectLanguage } from "@/lib/types";

export default function ProjectSettingsPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const router = useRouter();
  const { refresh } = useAuth();
  const { toast } = useToast();
  const [project, setProject] = useState<Project | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [saving, setSaving] = useState(false);

  const [langDialog, setLangDialog] = useState<{ mode: "add" } | { mode: "edit"; lang: ProjectLanguage } | null>(null);
  const [form, setForm] = useState({ code: "ar", tone: "neutral", formality: "neutral", style: "", context_notes: "" });
  const [langBusy, setLangBusy] = useState(false);
  const [deleteLang, setDeleteLang] = useState<ProjectLanguage | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const p = await api<Project>(`/api/projects/${id}`);
      setProject(p);
      setName(p.name);
      setDescription(p.description);
    } catch (err) {
      toast({ title: "Could not load project", description: errorMessage(err), variant: "error" });
    }
  }, [id, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!project) {
    return <div className="flex items-center gap-2 py-10 text-sm text-muted"><Spinner /> Loading settings…</div>;
  }

  const canManage = project.role === "owner" || project.role === "admin";
  const targets = project.languages.filter((l) => !l.is_source);
  const source = project.languages.find((l) => l.is_source);
  const maxLanguages = project.limits?.max_languages ?? 2;

  async function saveProject() {
    setSaving(true);
    try {
      await api(`/api/projects/${id}`, { method: "PATCH", body: { name: name.trim(), description: description.trim() } });
      toast({ title: "Project saved", variant: "success" });
      await load();
    } catch (err) {
      toast({ title: "Could not save", description: errorMessage(err), variant: "error" });
    } finally {
      setSaving(false);
    }
  }

  function openAdd() {
    const existing = new Set(project!.languages.map((l) => l.code));
    const next = LANGUAGES.find((l) => !existing.has(l.code))?.code ?? "ar";
    setForm({ code: next, tone: "neutral", formality: "neutral", style: "", context_notes: "" });
    setLangDialog({ mode: "add" });
  }

  function openEdit(lang: ProjectLanguage) {
    setForm({ code: lang.code, tone: lang.tone, formality: lang.formality, style: lang.style, context_notes: lang.context_notes });
    setLangDialog({ mode: "edit", lang });
  }

  async function saveLanguage() {
    if (!langDialog) return;
    setLangBusy(true);
    try {
      if (langDialog.mode === "add") {
        await api(`/api/projects/${id}/languages`, {
          method: "POST",
          body: { code: form.code, is_source: false, tone: form.tone, formality: form.formality, style: form.style, context_notes: form.context_notes },
        });
        toast({ title: `${languageName(form.code)} added`, variant: "success" });
      } else {
        await api(`/api/projects/${id}/languages/${langDialog.lang.code}`, {
          method: "PATCH",
          body: { tone: form.tone, formality: form.formality, style: form.style, context_notes: form.context_notes },
        });
        toast({ title: "Language settings saved", variant: "success" });
      }
      setLangDialog(null);
      await load();
    } catch (err) {
      toast({ title: "Could not save language", description: errorMessage(err), variant: "error" });
    } finally {
      setLangBusy(false);
    }
  }

  async function removeLanguage() {
    if (!deleteLang) return;
    setLangBusy(true);
    try {
      await api(`/api/projects/${id}/languages/${deleteLang.code}`, { method: "DELETE" });
      toast({ title: `${languageName(deleteLang.code)} removed`, description: "Its translations and glossary entries were deleted.", variant: "success" });
      setDeleteLang(null);
      await load();
    } catch (err) {
      toast({ title: "Could not remove language", description: errorMessage(err), variant: "error" });
    } finally {
      setLangBusy(false);
    }
  }

  async function deleteProject() {
    setDeleteBusy(true);
    try {
      await api(`/api/projects/${id}`, { method: "DELETE" });
      toast({ title: "Project deleted", variant: "success" });
      await refresh();
      router.push("/projects");
    } catch (err) {
      toast({ title: "Could not delete project", description: errorMessage(err), variant: "error" });
    } finally {
      setDeleteBusy(false);
    }
  }

  const existingCodes = new Set(project.languages.map((l) => l.code));

  return (
    <div className="max-w-4xl space-y-5">
      {!canManage && (
        <div className="rounded-lg border border-border bg-surface px-4 py-3 text-[13px] text-muted">
          You are a <span className="font-medium text-foreground">{project.role}</span> in this workspace. Only owners and admins can change project settings.
        </div>
      )}

      <Card>
        <CardHeader><CardTitle>Project details</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div>
            <Label htmlFor="p-name">Name</Label>
            <Input id="p-name" value={name} onChange={(e) => setName(e.target.value)} disabled={!canManage} maxLength={200} />
          </div>
          <div>
            <Label htmlFor="p-desc">Description</Label>
            <Textarea id="p-desc" value={description} onChange={(e) => setDescription(e.target.value)} disabled={!canManage} rows={3} maxLength={5000} />
          </div>
          <div className="flex items-center justify-between">
            <p className="text-xs text-subtle">Source language: <span className="text-muted">{languageLabel(project.source_language)}</span></p>
            <Button onClick={saveProject} disabled={!canManage || saving}>{saving ? <Spinner /> : <Save className="size-4" />} Save changes</Button>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <div>
            <CardTitle>Languages and translation style</CardTitle>
            <p className="mt-1 text-[13px] text-muted">Tone, formality, style and game context are sent to the AI provider with each translation request.</p>
          </div>
          <Button variant="secondary" size="sm" onClick={openAdd} disabled={!canManage}>
            <Plus className="size-3.5" /> Add language
          </Button>
        </CardHeader>
        <CardContent className="space-y-3">
          {source && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface px-4 py-3">
              <div className="flex items-center gap-2">
                <Globe2 className="size-4 text-muted" />
                <span className="text-[13.5px] font-medium">{languageName(source.code)}</span>
                <span className="font-mono text-[11px] text-subtle">{source.code}</span>
              </div>
              <Badge variant="outline">Source language</Badge>
            </div>
          )}
          {targets.map((l) => (
            <div key={l.code} className="rounded-lg border border-border bg-surface px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[13.5px] font-medium">{languageName(l.code)}</span>
                  <span className="font-mono text-[11px] text-subtle">{l.code}</span>
                  {isRtlLanguage(l.code) && <Badge variant="accent">RTL</Badge>}
                  <Badge variant="outline">Tone: {l.tone}</Badge>
                  <Badge variant="outline">Formality: {l.formality}</Badge>
                </div>
                <div className="flex items-center gap-1">
                  <Button size="sm" variant="ghost" onClick={() => openEdit(l)} disabled={!canManage}>Edit</Button>
                  <button onClick={() => setDeleteLang(l)} disabled={!canManage} className="rounded-md p-1.5 text-muted hover:bg-danger-soft hover:text-danger disabled:opacity-40" aria-label={`Remove ${l.code}`}>
                    <Trash2 className="size-4" />
                  </button>
                </div>
              </div>
              {(l.style || l.context_notes) && (
                <div className="mt-2 space-y-1 text-xs leading-relaxed text-muted">
                  {l.style && <p><span className="text-subtle">Style:</span> {l.style}</p>}
                  {l.context_notes && <p><span className="text-subtle">Context:</span> {l.context_notes}</p>}
                </div>
              )}
            </div>
          ))}
          <p className="text-xs text-subtle">{targets.length} / {maxLanguages} target languages used on the {project.limits?.name ?? ""} plan.</p>
        </CardContent>
      </Card>

      <Card className="border-danger/30">
        <CardHeader><CardTitle className="text-danger">Danger zone</CardTitle></CardHeader>
        <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-[13px] leading-relaxed text-muted">Delete this project and all of its files, strings, translations, glossary entries, QA reports and jobs. This cannot be undone.</p>
          <Button variant="danger" onClick={() => setConfirmDelete(true)} disabled={!canManage} className="shrink-0">Delete project</Button>
        </CardContent>
      </Card>

      {/* Add / edit language */}
      <Dialog
        open={!!langDialog}
        onClose={() => setLangDialog(null)}
        title={langDialog?.mode === "edit" ? `Edit ${languageName(langDialog.lang.code)}` : "Add target language"}
        description="These settings guide manual translators and the AI provider."
        footer={
          <>
            <Button variant="ghost" onClick={() => setLangDialog(null)}>Cancel</Button>
            <Button onClick={saveLanguage} disabled={langBusy}>{langBusy ? <Spinner /> : null} {langDialog?.mode === "edit" ? "Save language" : "Add language"}</Button>
          </>
        }
      >
        <div className="space-y-4">
          {langDialog?.mode === "add" && (
            <div>
              <Label htmlFor="lang-code">Language</Label>
              <Select id="lang-code" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })}>
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code} disabled={existingCodes.has(l.code) || l.code === project.source_language}>
                    {l.name} ({l.native}){existingCodes.has(l.code) ? " — already added" : ""}
                  </option>
                ))}
              </Select>
              {isRtlLanguage(form.code) && <p className="mt-1.5 text-xs text-accent">This language uses right-to-left text. The editor switches direction for translations only.</p>}
            </div>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="lang-tone">Tone</Label>
              <Select id="lang-tone" value={form.tone} onChange={(e) => setForm({ ...form, tone: e.target.value })}>
                {TONE_OPTIONS.map((t) => <option key={t} value={t}>{t}</option>)}
              </Select>
            </div>
            <div>
              <Label htmlFor="lang-formality">Formality</Label>
              <Select id="lang-formality" value={form.formality} onChange={(e) => setForm({ ...form, formality: e.target.value })}>
                {FORMALITY_OPTIONS.map((t) => <option key={t} value={t}>{t}</option>)}
              </Select>
            </div>
          </div>
          <div>
            <Label htmlFor="lang-style">Preferred writing style (optional)</Label>
            <Input id="lang-style" value={form.style} onChange={(e) => setForm({ ...form, style: e.target.value })} placeholder="Short UI labels, no slang, keep character names in Latin script" maxLength={2000} />
          </div>
          <div>
            <Label htmlFor="lang-context">Game context notes (optional)</Label>
            <Textarea id="lang-context" value={form.context_notes} onChange={(e) => setForm({ ...form, context_notes: e.target.value })} placeholder="Fantasy RPG. The player is a young blacksmith. Spoken dialogue is informal." rows={3} maxLength={5000} />
          </div>
        </div>
      </Dialog>

      {/* Remove language */}
      <Dialog
        open={!!deleteLang}
        onClose={() => setDeleteLang(null)}
        title={`Remove ${deleteLang ? languageName(deleteLang.code) : ""}?`}
        description="All translations and glossary entries for this language are deleted from this project."
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleteLang(null)}>Cancel</Button>
            <Button variant="danger" onClick={removeLanguage} disabled={langBusy}>Remove language</Button>
          </>
        }
      >
        <p className="text-[13px] text-muted">This cannot be undone.</p>
      </Dialog>

      {/* Delete project */}
      <Dialog
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title="Delete project?"
        description="All project data is permanently deleted."
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setConfirmDelete(false)}>Cancel</Button>
            <Button variant="danger" onClick={deleteProject} disabled={deleteBusy}>Delete project</Button>
          </>
        }
      >
        <p className="text-[13px] text-muted">Project: <span className="font-medium text-foreground">{project.name}</span></p>
      </Dialog>
    </div>
  );
}

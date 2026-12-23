"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Copy, FolderKanban, MoreHorizontal, Plus, Search, Trash2 } from "lucide-react";
import { CreateProjectDialog } from "@/components/create-project-dialog";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Dialog } from "@/components/ui/dialog";
import { Badge, EmptyState, PageHeader, Skeleton } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { languageName } from "@/lib/languages";
import type { Project } from "@/lib/types";
import { formatNumber, timeAgo } from "@/lib/utils";

export default function ProjectsPage() {
  const router = useRouter();
  const { workspace, refresh } = useAuth();
  const { toast } = useToast();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Project | null>(null);
  const [menuFor, setMenuFor] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      setProjects(await api<Project[]>("/api/projects"));
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function duplicate(p: Project) {
    setBusyId(p.id);
    setMenuFor(null);
    try {
      const copy = await api<Project>(`/api/projects/${p.id}/duplicate`, { method: "POST" });
      toast({ title: "Project duplicated", description: `${copy.name} was created without translations.`, variant: "success" });
      await load();
      await refresh();
    } catch (err) {
      toast({ title: "Could not duplicate", description: errorMessage(err), variant: "error" });
    } finally {
      setBusyId(null);
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    setBusyId(deleteTarget.id);
    try {
      await api(`/api/projects/${deleteTarget.id}`, { method: "DELETE" });
      toast({ title: "Project deleted", description: deleteTarget.name, variant: "success" });
      setDeleteTarget(null);
      await load();
      await refresh();
    } catch (err) {
      toast({ title: "Could not delete", description: errorMessage(err), variant: "error" });
    } finally {
      setBusyId(null);
    }
  }

  const filtered = (projects ?? []).filter(
    (p) => !search.trim() || p.name.toLowerCase().includes(search.toLowerCase()) || p.description.toLowerCase().includes(search.toLowerCase()),
  );

  return (
    <div>
      <PageHeader
        title="Projects"
        description="Each project is one game with its own files, languages, glossary and QA reports."
        actions={<Button onClick={() => setDialogOpen(true)}><Plus className="size-4" /> New project</Button>}
      />

      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative w-full sm:max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-subtle" />
          <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search projects…" className="pl-8" />
        </div>
        <p className="text-xs text-subtle">
          {projects ? `${projects.length} / ${workspace?.limits.max_projects ?? "∞"} projects used on the ${workspace?.plan_name ?? ""} plan` : ""}
        </p>
      </div>

      {error && (
        <div className="mb-4 rounded-xl border border-danger/30 bg-danger-soft p-4 text-sm text-danger">
          {error} <button onClick={load} className="underline">Try again</button>
        </div>
      )}

      {!projects ? (
        <div className="grid gap-4 md:grid-cols-2">
          {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-40" />)}
        </div>
      ) : projects.length === 0 ? (
        <EmptyState
          icon={<FolderKanban className="size-5" />}
          title="No projects yet"
          description="Create a project for your game, add target languages, then import your first localization file."
          action={<Button onClick={() => setDialogOpen(true)}><Plus className="size-4" /> New project</Button>}
        />
      ) : filtered.length === 0 ? (
        <EmptyState icon={<Search className="size-5" />} title="No projects match your search" description="Try a different name." />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {filtered.map((p) => {
            const targets = p.languages.filter((l) => !l.is_source);
            const slots = targets.reduce((sum, l) => sum + l.stats.total, 0);
            const translated = targets.reduce((sum, l) => sum + l.stats.translated, 0);
            const progress = slots ? Math.round((translated / slots) * 100) : 0;
            return (
              <Card key={p.id} className="relative flex flex-col p-5 transition-colors hover:border-border-strong">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <Link href={`/projects/${p.id}`} className="block truncate text-[15px] font-semibold text-foreground hover:text-[#c4b5fd]">
                      {p.name}
                    </Link>
                    <p className="mt-1 line-clamp-2 min-h-[18px] text-[13px] leading-relaxed text-muted">{p.description || "No description"}</p>
                  </div>
                  <div className="relative">
                    <button onClick={() => setMenuFor(menuFor === p.id ? null : p.id)} className="rounded-md p-1.5 text-muted hover:bg-elevated hover:text-foreground" aria-label="Project actions">
                      <MoreHorizontal className="size-4" />
                    </button>
                    {menuFor === p.id && (
                      <>
                        <div className="fixed inset-0 z-10" onClick={() => setMenuFor(null)} />
                        <div className="absolute right-0 top-8 z-20 w-40 rounded-lg border border-border bg-elevated p-1 shadow-xl">
                          <button onClick={() => { setMenuFor(null); router.push(`/projects/${p.id}/settings`); }} className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[13px] text-muted hover:bg-card hover:text-foreground">
                            Project settings
                          </button>
                          <button onClick={() => duplicate(p)} disabled={busyId === p.id} className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[13px] text-muted hover:bg-card hover:text-foreground">
                            <Copy className="size-3.5" /> Duplicate
                          </button>
                          <button onClick={() => { setMenuFor(null); setDeleteTarget(p); }} className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[13px] text-danger hover:bg-danger-soft">
                            <Trash2 className="size-3.5" /> Delete
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-2 text-[11.5px]">
                  <Badge variant="outline">Source: {languageName(p.source_language)}</Badge>
                  {targets.map((l) => <Badge key={l.code} variant="primary">{languageName(l.code)}</Badge>)}
                  {targets.length === 0 && <span className="text-subtle">No target languages</span>}
                </div>

                <div className="mt-4">
                  <div className="mb-1.5 flex items-center justify-between text-xs">
                    <span className="text-muted">{formatNumber(p.total_strings)} strings · {p.files} file{p.files === 1 ? "" : "s"}</span>
                    <span className="font-medium text-foreground">{progress}%</span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-elevated">
                    <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${progress}%` }} />
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-border pt-3.5">
                  <span className="text-[11px] text-subtle">Updated {timeAgo(p.updated_at)}</span>
                  <Link href={`/projects/${p.id}`}><Button variant="secondary" size="sm">Open project</Button></Link>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <CreateProjectDialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        onCreated={async (p) => {
          await refresh();
          await load();
          router.push(`/projects/${p.id}/files`);
        }}
        maxLanguages={workspace?.limits.max_languages}
        maxProjects={workspace?.limits.max_projects}
        currentProjects={projects?.length}
      />

      <Dialog
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        title="Delete project?"
        description="This permanently deletes the files, strings, translations, glossary, QA reports and jobs of this project."
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleteTarget(null)}>Cancel</Button>
            <Button variant="danger" onClick={confirmDelete} disabled={busyId === deleteTarget?.id}>Delete project</Button>
          </>
        }
      >
        <p className="text-[13px] text-muted">
          Project: <span className="font-medium text-foreground">{deleteTarget?.name}</span>. This action cannot be undone.
        </p>
      </Dialog>
    </div>
  );
}

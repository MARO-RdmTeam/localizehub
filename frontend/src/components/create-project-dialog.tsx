"use client";

import { useEffect, useMemo, useState } from "react";
import { Check, Globe2, Search } from "lucide-react";
import { Dialog } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { Spinner } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { LANGUAGES, isRtlLanguage, languageLabel } from "@/lib/languages";
import type { Project } from "@/lib/types";
import { cn } from "@/lib/utils";

export function CreateProjectDialog({
  open,
  onClose,
  onCreated,
  maxLanguages,
  maxProjects,
  currentProjects,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (p: Project) => void;
  maxLanguages?: number;
  maxProjects?: number;
  currentProjects?: number;
}) {
  const { toast } = useToast();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [source, setSource] = useState("en");
  const [targets, setTargets] = useState<string[]>([]);
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) {
      setName("");
      setDescription("");
      setSource("en");
      setTargets([]);
      setFilter("");
      setError(null);
    }
  }, [open]);

  const limit = maxLanguages ?? 2;
  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase();
    return LANGUAGES.filter(
      (l) => l.code !== source && (!q || l.name.toLowerCase().includes(q) || l.native.toLowerCase().includes(q) || l.code.includes(q)),
    );
  }, [filter, source]);

  function toggleTarget(code: string) {
    setTargets((prev) => {
      if (prev.includes(code)) return prev.filter((c) => c !== code);
      if (prev.length >= limit) {
        toast({ title: `Your plan allows ${limit} target language${limit === 1 ? "" : "s"} per project`, variant: "error" });
        return prev;
      }
      return [...prev, code];
    });
  }

  async function submit() {
    setError(null);
    if (!name.trim()) return setError("Give the project a name.");
    if (targets.length === 0) return setError("Select at least one target language.");
    setBusy(true);
    try {
      const project = await api<Project>("/api/projects", {
        method: "POST",
        body: { name: name.trim(), description: description.trim(), source_language: source, target_languages: targets },
      });
      toast({ title: "Project created", description: `${project.name} is ready for files.`, variant: "success" });
      onCreated(project);
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create the project.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="New project"
      description="Name your game, choose the source language, and pick the languages you want to translate into."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} disabled={busy}>{busy ? <Spinner /> : null} Create project</Button>
        </>
      }
    >
      <div className="space-y-4">
        {error && <div className="rounded-lg border border-danger/30 bg-danger-soft px-3 py-2 text-[13px] text-danger">{error}</div>}
        {typeof maxProjects === "number" && typeof currentProjects === "number" && currentProjects >= maxProjects && (
          <div className="rounded-lg border border-warning/30 bg-warning/10 px-3 py-2 text-[13px] text-warning">
            You have reached the {maxProjects}-project limit of your plan. Upgrade in Settings to add more projects.
          </div>
        )}
        <div>
          <Label htmlFor="project-name">Project name</Label>
          <Input id="project-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Starfall Chronicles" maxLength={200} autoFocus />
        </div>
        <div>
          <Label htmlFor="project-desc">Description (optional)</Label>
          <Textarea id="project-desc" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="A 2D fantasy RPG made in Unity…" rows={2} className="min-h-16" maxLength={5000} />
        </div>
        <div>
          <Label htmlFor="source-lang">Source language</Label>
          <Select id="source-lang" value={source} onChange={(e) => { setSource(e.target.value); setTargets((prev) => prev.filter((c) => c !== e.target.value)); }}>
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>{l.name} ({l.native})</option>
            ))}
          </Select>
        </div>
        <div>
          <div className="mb-1.5 flex items-center justify-between">
            <Label className="mb-0">Target languages</Label>
            <span className="text-xs text-subtle">{targets.length} / {limit} selected</span>
          </div>
          <div className="relative mb-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-subtle" />
            <Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Search languages…" className="pl-8" />
          </div>
          {targets.length > 0 && (
            <div className="mb-2 flex flex-wrap gap-1.5">
              {targets.map((code) => (
                <button key={code} onClick={() => toggleTarget(code)} className="inline-flex items-center gap-1.5 rounded-md border border-primary/40 bg-primary-soft px-2 py-1 text-xs text-[#d8ccff]">
                  {languageLabel(code)} <span className="text-subtle">×</span>
                </button>
              ))}
            </div>
          )}
          <div className="grid max-h-48 grid-cols-1 gap-1 overflow-y-auto rounded-lg border border-border bg-surface p-1.5 scrollbar-thin sm:grid-cols-2">
            {filtered.map((l) => {
              const selected = targets.includes(l.code);
              return (
                <button
                  key={l.code}
                  onClick={() => toggleTarget(l.code)}
                  className={cn(
                    "flex items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-left text-[13px] transition-colors",
                    selected ? "bg-primary-soft text-[#e4dcff]" : "text-muted hover:bg-elevated hover:text-foreground",
                  )}
                >
                  <span className="truncate">
                    {l.name} <span className="text-subtle">{l.native}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-1.5">
                    {isRtlLanguage(l.code) && <span className="rounded bg-accent-soft px-1 text-[10px] text-accent">RTL</span>}
                    {selected && <Check className="size-3.5 text-primary" />}
                  </span>
                </button>
              );
            })}
            {filtered.length === 0 && <p className="col-span-full px-3 py-4 text-center text-xs text-subtle">No languages match your search.</p>}
          </div>
        </div>
        <p className="flex items-center gap-1.5 text-xs text-subtle">
          <Globe2 className="size-3.5" /> Arabic and other RTL languages get right-to-left editing and preview automatically.
        </p>
      </div>
    </Dialog>
  );
}

"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowLeft, BookOpen, Download, FileText, LayoutDashboard, ListChecks, PenLine, Settings2 } from "lucide-react";
import { Badge, Spinner } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { languageName } from "@/lib/languages";
import type { Project } from "@/lib/types";
import { cn } from "@/lib/utils";

const ICONS = {
  overview: LayoutDashboard,
  files: FileText,
  editor: PenLine,
  glossary: BookOpen,
  qa: ListChecks,
  export: Download,
  settings: Settings2,
};

export default function ProjectLayout({ children }: { children: React.ReactNode }) {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const pathname = usePathname();
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    api<Project>(`/api/projects/${id}`)
      .then((p) => alive && setProject(p))
      .catch((err) => alive && setError(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, [id]);

  if (error) {
    return (
      <div className="rounded-xl border border-danger/30 bg-danger-soft p-5 text-sm text-danger">
        {error}
        <div className="mt-3"><Link href="/projects" className="underline">Back to projects</Link></div>
      </div>
    );
  }

  if (!project) {
    return (
      <div className="flex items-center gap-2 py-16 text-sm text-muted"><Spinner /> Loading project…</div>
    );
  }

  const base = `/projects/${id}`;
  const targets = project.languages.filter((l) => !l.is_source);
  const tabs = [
    { key: "overview", label: "Overview", href: base, active: pathname === base },
    { key: "files", label: "Files", href: `${base}/files`, active: pathname === `${base}/files` },
    { key: "editor", label: "Editor", href: `${base}/editor`, active: pathname === `${base}/editor` },
    { key: "glossary", label: "Glossary", href: `${base}/glossary`, active: pathname === `${base}/glossary` },
    { key: "qa", label: "QA", href: `${base}/qa`, active: pathname === `${base}/qa` },
    { key: "export", label: "Export", href: `${base}/export`, active: pathname === `${base}/export` },
    { key: "settings", label: "Settings", href: `${base}/settings`, active: pathname === `${base}/settings` },
  ];

  return (
    <div>
      <div className="mb-5">
        <Link href="/projects" className="mb-3 inline-flex items-center gap-1.5 text-xs text-muted hover:text-foreground">
          <ArrowLeft className="size-3.5" /> Projects
        </Link>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="min-w-0">
            <h1 className="truncate text-xl font-semibold tracking-tight text-foreground">{project.name}</h1>
            <p className="mt-1 line-clamp-1 text-sm text-muted">{project.description || "No description"}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="outline">Source: {languageName(project.source_language)}</Badge>
            {targets.map((l) => <Badge key={l.code} variant="primary">{languageName(l.code)}</Badge>)}
            {project.role && (
              <Badge variant={project.role === "owner" || project.role === "admin" ? "accent" : "default"}>
                {project.role}
              </Badge>
            )}
          </div>
        </div>
      </div>

      <div className="mb-6 flex gap-1 overflow-x-auto border-b border-border scrollbar-thin">
        {tabs.map((t) => {
          const Icon = ICONS[t.key as keyof typeof ICONS];
          return (
            <Link
              key={t.key}
              href={t.href}
              className={cn(
                "-mb-px flex shrink-0 items-center gap-1.5 border-b-2 px-3.5 py-2.5 text-[13px] font-medium transition-colors",
                t.active
                  ? "border-primary text-foreground"
                  : "border-transparent text-muted hover:text-foreground",
              )}
            >
              <Icon className="size-3.5" /> {t.label}
            </Link>
          );
        })}
      </div>

      {children}
    </div>
  );
}

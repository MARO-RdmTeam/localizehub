"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { AlertCircle, CheckCircle2, FileCode2, Trash2, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Badge, EmptyState, Spinner } from "@/components/ui/primitives";
import { Table, TableWrap, Td, Th } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Project, UploadedFile } from "@/lib/types";
import { SUPPORTED_LABELS, uploadOne } from "@/lib/upload";
import { cn, formatBytes, formatDateTime } from "@/lib/utils";

type UploadRow = { name: string; status: "uploading" | "done" | "error"; message?: string; warnings?: string[] };

export default function ProjectFilesPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const { workspace } = useAuth();
  const { toast } = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<UploadedFile[] | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [uploads, setUploads] = useState<UploadRow[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<UploadedFile | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [f, p] = await Promise.all([
        api<UploadedFile[]>(`/api/projects/${id}/files`),
        api<Project>(`/api/projects/${id}`),
      ]);
      setFiles(f);
      setProject(p);
    } catch (err) {
      toast({ title: "Could not load files", description: errorMessage(err), variant: "error" });
    }
  }, [id, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const allowedFormats: string[] = project?.limits?.formats ?? workspace?.limits.formats ?? ["json", "csv", "txt", "po", "yaml"];

  async function handleFiles(list: FileList | File[]) {
    const arr = Array.from(list);
    if (!arr.length) return;
    setUploads((prev) => [...arr.map((f) => ({ name: f.name, status: "uploading" as const })), ...prev].slice(0, 30));
    for (const file of arr) {
      try {
        const res = await uploadOne(id, file);
        setUploads((prev) =>
          prev.map((u) => (u.name === file.name && u.status === "uploading" ? { ...u, status: "done", message: `${res.translatable_count ?? res.string_count} translatable strings`, warnings: res.warnings } : u)),
        );
        if (res.warnings?.length) {
          toast({ title: `${file.name} imported`, description: res.warnings.join(" "), variant: "default" });
        }
      } catch (err) {
        setUploads((prev) =>
          prev.map((u) => (u.name === file.name && u.status === "uploading" ? { ...u, status: "error", message: errorMessage(err) } : u)),
        );
      }
    }
    await load();
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    setBusy(true);
    try {
      await api(`/api/files/${deleteTarget.id}`, { method: "DELETE" });
      toast({ title: "File deleted", description: deleteTarget.filename, variant: "success" });
      setDeleteTarget(null);
      await load();
    } catch (err) {
      toast({ title: "Could not delete file", description: errorMessage(err), variant: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader>
          <CardTitle>Import localization files</CardTitle>
          <p className="text-[13px] text-muted">
            Files are parsed as data and never executed. Only the strings that look translatable are extracted; metadata is kept unchanged for export.
          </p>
        </CardHeader>
        <CardContent>
          <div
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => { e.preventDefault(); setDragOver(false); if (e.dataTransfer.files?.length) void handleFiles(e.dataTransfer.files); }}
            className={cn(
              "flex flex-col items-center justify-center rounded-xl border border-dashed px-6 py-10 text-center transition-colors",
              dragOver ? "border-primary bg-primary-soft/50" : "border-border bg-surface",
            )}
          >
            <span className="flex size-11 items-center justify-center rounded-lg border border-border bg-elevated text-primary"><Upload className="size-5" /></span>
            <p className="mt-3 text-[14px] font-medium text-foreground">Drop files here, or choose files</p>
            <p className="mt-1 text-xs text-muted">Up to 10 MB per file. You can select many files at once.</p>
            <input
              ref={inputRef}
              type="file"
              multiple
              className="hidden"
              accept=".json,.csv,.tsv,.txt,.po,.pot,.yaml,.yml,.xlf,.xliff,.resx,.xml"
              onChange={(e) => { if (e.target.files) void handleFiles(e.target.files); e.target.value = ""; }}
            />
            <Button className="mt-4" onClick={() => inputRef.current?.click()}>
              <Upload className="size-4" /> Choose files
            </Button>
            <div className="mt-4 flex flex-wrap items-center justify-center gap-1.5">
              {(["json", "csv", "txt", "po", "yaml", "xliff", "resx", "xml"] as const).map((f) => {
                const allowed = allowedFormats.includes(f);
                return (
                  <span key={f} className={cn("rounded border px-1.5 py-0.5 text-[10.5px] font-medium", allowed ? "border-border bg-elevated text-muted" : "border-border/50 text-subtle line-through")} title={allowed ? "Included in your plan" : "Upgrade your plan to use this format"}>
                    {SUPPORTED_LABELS[f]}
                  </span>
                );
              })}
            </div>
            <p className="mt-2 text-[11px] text-subtle">Formats in your {workspace?.plan_name ?? ""} plan are shown without a line. Others need an upgrade.</p>
          </div>

          {uploads.length > 0 && (
            <div className="mt-4 space-y-2">
              {uploads.map((u, i) => (
                <div key={`${u.name}-${i}`} className={cn("flex items-start gap-2.5 rounded-lg border px-3 py-2 text-[12.5px]", u.status === "error" ? "border-danger/30 bg-danger-soft" : u.status === "done" ? "border-success/25 bg-success/5" : "border-border bg-surface")}>
                  {u.status === "uploading" ? <Spinner className="mt-0.5 size-3.5 text-muted" /> : u.status === "done" ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" /> : <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" />}
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium text-foreground">{u.name}</p>
                    {u.message && <p className={cn("mt-0.5 leading-relaxed", u.status === "error" ? "text-danger" : "text-muted")}>{u.message}</p>}
                    {u.warnings?.map((w, wi) => <p key={wi} className="mt-0.5 text-[11.5px] leading-relaxed text-warning">{w}</p>)}
                  </div>
                  {u.status !== "uploading" && (
                    <button onClick={() => setUploads((prev) => prev.filter((_, idx) => idx !== i))} className="text-subtle hover:text-foreground" aria-label="Dismiss">×</button>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <div>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[15px] font-semibold">Project files</h2>
          {project && <span className="text-xs text-subtle">{project.total_strings.toLocaleString()} translatable strings in total</span>}
        </div>
        {!files ? (
          <div className="h-40 animate-pulse rounded-xl border border-border bg-card" />
        ) : files.length === 0 ? (
          <EmptyState icon={<FileCode2 className="size-5" />} title="No files imported yet" description="Upload your first localization file above. You can then open the editor to translate." />
        ) : (
          <TableWrap>
            <Table>
              <thead>
                <tr>
                  <Th>File</Th>
                  <Th>Format</Th>
                  <Th>Size</Th>
                  <Th>Strings</Th>
                  <Th>Encoding</Th>
                  <Th>Imported</Th>
                  <Th className="text-right">Actions</Th>
                </tr>
              </thead>
              <tbody>
                {files.map((f) => (
                  <tr key={f.id} className="hover:bg-elevated/40">
                    <Td>
                      <div className="flex items-center gap-2">
                        <FileCode2 className="size-4 shrink-0 text-primary" />
                        <span className="max-w-[260px] truncate font-medium">{f.filename}</span>
                        {f.status === "error" && <Badge variant="danger">error</Badge>}
                      </div>
                    </Td>
                    <Td><Badge variant="primary">{f.format_label}</Badge></Td>
                    <Td className="text-muted">{formatBytes(f.size_bytes)}</Td>
                    <Td>
                      <span className="font-medium">{f.translatable_count ?? f.string_count}</span>
                      <span className="text-subtle"> translatable</span>
                    </Td>
                    <Td className="font-mono text-xs text-muted">{f.encoding}</Td>
                    <Td className="text-xs text-muted">{formatDateTime(f.created_at)}</Td>
                    <Td className="text-right">
                      <button onClick={() => setDeleteTarget(f)} className="rounded-md p-1.5 text-muted hover:bg-danger-soft hover:text-danger" aria-label={`Delete ${f.filename}`}>
                        <Trash2 className="size-4" />
                      </button>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </TableWrap>
        )}
      </div>

      <Dialog
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        title="Delete file?"
        description="All strings and translations of this file are deleted. Other files are not changed."
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleteTarget(null)}>Cancel</Button>
            <Button variant="danger" onClick={confirmDelete} disabled={busy}>Delete file</Button>
          </>
        }
      >
        <p className="text-[13px] text-muted">File: <span className="font-medium text-foreground">{deleteTarget?.filename}</span></p>
      </Dialog>
    </div>
  );
}

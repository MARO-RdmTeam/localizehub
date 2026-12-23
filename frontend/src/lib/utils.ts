import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatNumber(n: number): string {
  return new Intl.NumberFormat("en-US").format(n ?? 0);
}

export function formatBytes(bytes: number): string {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const i = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}

export function formatDate(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value.endsWith("Z") ? value : value + "Z");
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

export function formatDateTime(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value.endsWith("Z") ? value : value + "Z");
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function timeAgo(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value.endsWith("Z") ? value : value + "Z");
  if (Number.isNaN(d.getTime())) return value;
  const seconds = Math.floor((Date.now() - d.getTime()) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days}d ago`;
  return formatDate(value);
}

export type TranslationStatus = "untranslated" | "ai_draft" | "in_review" | "approved" | "needs_changes";

export const STATUS_META: Record<TranslationStatus, { label: string; dot: string; badge: string }> = {
  untranslated: { label: "Untranslated", dot: "bg-subtle", badge: "bg-elevated text-muted border-border" },
  ai_draft: { label: "AI Draft", dot: "bg-accent", badge: "bg-accent-soft text-accent border-accent/30" },
  in_review: { label: "In Review", dot: "bg-warning", badge: "bg-warning/10 text-warning border-warning/30" },
  approved: { label: "Approved", dot: "bg-success", badge: "bg-success/10 text-success border-success/30" },
  needs_changes: { label: "Needs Changes", dot: "bg-danger", badge: "bg-danger-soft text-danger border-danger/30" },
};

export const STATUS_ORDER: TranslationStatus[] = ["untranslated", "ai_draft", "in_review", "approved", "needs_changes"];

export const SEVERITY_META: Record<string, { label: string; badge: string }> = {
  error: { label: "Error", badge: "bg-danger-soft text-danger border-danger/30" },
  warning: { label: "Warning", badge: "bg-warning/10 text-warning border-warning/30" },
  info: { label: "Info", badge: "bg-accent-soft text-accent border-accent/30" },
};

export function initials(name?: string | null): string {
  if (!name) return "?";
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? "")
    .join("");
}

export function slugify(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
}

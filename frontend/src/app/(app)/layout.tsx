"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ChevronsUpDown, FolderKanban, LayoutDashboard, LogOut, Menu, Settings, Users, X } from "lucide-react";
import { Logo } from "@/components/logo";
import { Badge, Spinner } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cn, initials } from "@/lib/utils";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/projects", label: "Projects", icon: FolderKanban },
  { href: "/workspace", label: "Workspace", icon: Users },
  { href: "/settings", label: "Settings", icon: Settings },
];

type WsOption = { id: string; name: string; plan_name: string; role: string; active: boolean };

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, workspace, loading, logout, refresh } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [wsOpen, setWsOpen] = useState(false);
  const [workspaces, setWorkspaces] = useState<WsOption[]>([]);

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  useEffect(() => {
    setMobileOpen(false);
    setWsOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!user) return;
    api<WsOption[]>("/api/workspaces")
      .then((list) => setWorkspaces(Array.isArray(list) ? list : []))
      .catch(() => undefined);
  }, [user, workspace?.id]);

  async function switchWorkspace(id: string) {
    try {
      await api(`/api/workspaces/${id}/switch`, { method: "POST" });
      await refresh();
      setWsOpen(false);
      router.push("/dashboard");
    } catch {
      /* ignore */
    }
  }

  if (loading || !user || !workspace) {
    return (
      <div className="flex min-h-screen items-center justify-center gap-2 text-sm text-muted">
        <Spinner /> Loading your workspace…
      </div>
    );
  }

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between border-b border-border px-4">
        <Logo href="/dashboard" />
        <button className="rounded-md p-1.5 text-muted hover:bg-elevated lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close menu">
          <X className="size-4" />
        </button>
      </div>

      <div className="relative px-3 pt-3">
        <button
          onClick={() => setWsOpen(!wsOpen)}
          className="flex w-full items-center justify-between gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-left transition-colors hover:border-border-strong"
        >
          <span className="min-w-0">
            <span className="block truncate text-[13px] font-medium text-foreground">{workspace.name}</span>
            <span className="block text-[11px] text-subtle">{workspace.plan_name} · {workspace.role}</span>
          </span>
          <ChevronsUpDown className="size-3.5 shrink-0 text-subtle" />
        </button>
        {wsOpen && workspaces.length > 1 && (
          <div className="absolute left-3 right-3 top-[58px] z-30 rounded-lg border border-border bg-elevated p-1 shadow-xl">
            {workspaces.map((w) => (
              <button
                key={w.id}
                onClick={() => switchWorkspace(w.id)}
                className={cn("flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-2 text-left text-[12.5px] hover:bg-card", w.active ? "text-foreground" : "text-muted")}
              >
                <span className="truncate">{w.name}</span>
                <span className="text-[10px] uppercase tracking-wide text-subtle">{w.role}</span>
              </button>
            ))}
          </div>
        )}
      </div>

      <nav className="mt-4 flex-1 space-y-0.5 overflow-y-auto px-3 scrollbar-thin">
        {NAV.map((item) => {
          const active = pathname === item.href || pathname.startsWith(item.href + "/");
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13.5px] font-medium transition-colors",
                active ? "bg-primary-soft text-[#d8ccff]" : "text-muted hover:bg-elevated hover:text-foreground",
              )}
            >
              <item.icon className="size-4" />
              {item.label}
            </Link>
          );
        })}
        <div className="pt-5">
          <p className="px-3 text-[10px] font-semibold uppercase tracking-wider text-subtle">Plan usage</p>
          <div className="mx-3 mt-2 rounded-lg border border-border bg-surface p-3">
            <div className="flex items-center justify-between text-[11.5px] text-muted">
              <span>AI characters</span>
              <span className="text-foreground">
                {workspace.usage.ai_chars_used.toLocaleString()} / {workspace.usage.ai_chars_limit.toLocaleString()}
              </span>
            </div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-elevated">
              <div
                className="h-full rounded-full bg-primary"
                style={{ width: `${Math.min(100, workspace.usage.ai_chars_limit ? (workspace.usage.ai_chars_used / workspace.usage.ai_chars_limit) * 100 : 0)}%` }}
              />
            </div>
            <p className="mt-2 text-[11px] text-subtle">
              {workspace.usage.projects ?? 0} / {workspace.limits.max_projects ?? "∞"} projects
            </p>
          </div>
        </div>
      </nav>

      <div className="border-t border-border p-3">
        <div className="flex items-center gap-2.5 rounded-lg px-1.5 py-1.5">
          <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-primary to-accent text-[11px] font-semibold text-white">
            {initials(user.name)}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-[13px] font-medium text-foreground">{user.name}</p>
            <p className="truncate text-[11px] text-subtle">{user.email}</p>
          </div>
          <button onClick={logout} className="rounded-md p-1.5 text-muted hover:bg-elevated hover:text-foreground" title="Sign out" aria-label="Sign out">
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r border-border bg-surface lg:block">{sidebar}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 border-r border-border bg-surface">{sidebar}</aside>
        </div>
      )}
      <div className="lg:pl-60">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-border bg-background/90 px-4 backdrop-blur-md lg:hidden">
          <button className="rounded-md p-2 text-muted hover:bg-elevated" onClick={() => setMobileOpen(true)} aria-label="Open menu">
            <Menu className="size-5" />
          </button>
          <Logo href="/dashboard" />
          <Badge variant="primary" className="ml-auto">{workspace.plan_name}</Badge>
        </header>
        <main className="mx-auto w-full max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">{children}</main>
      </div>
    </div>
  );
}

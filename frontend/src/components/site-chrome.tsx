"use client";

import Link from "next/link";
import { ArrowRight, Menu, X } from "lucide-react";
import { useState } from "react";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";

const NAV = [
  { href: "/#features", label: "Features" },
  { href: "/#formats", label: "Formats" },
  { href: "/#arabic", label: "Arabic" },
  { href: "/pricing", label: "Pricing" },
  { href: "/#faq", label: "FAQ" },
];

export function SiteHeader() {
  const { user, loading } = useAuth();
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-40 border-b border-border/70 bg-background/85 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <Logo />
        <nav className="hidden items-center gap-1 md:flex">
          {NAV.map((item) => (
            <Link key={item.href} href={item.href} className="rounded-md px-3 py-1.5 text-[13.5px] text-muted transition-colors hover:bg-elevated hover:text-foreground">
              {item.label}
            </Link>
          ))}
        </nav>
        <div className="hidden items-center gap-2 md:flex">
          {!loading && user ? (
            <Link href="/dashboard">
              <Button size="sm">
                Open dashboard <ArrowRight className="size-3.5" />
              </Button>
            </Link>
          ) : (
            <>
              <Link href="/login">
                <Button variant="ghost" size="sm">Sign in</Button>
              </Link>
              <Link href="/register">
                <Button size="sm">Start for Free</Button>
              </Link>
            </>
          )}
        </div>
        <button className="rounded-md p-2 text-muted hover:bg-elevated md:hidden" onClick={() => setOpen(!open)} aria-label="Toggle menu">
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
      </div>
      {open && (
        <div className="border-t border-border bg-background px-4 py-3 md:hidden">
          <nav className="flex flex-col gap-1">
            {NAV.map((item) => (
              <Link key={item.href} href={item.href} onClick={() => setOpen(false)} className="rounded-md px-3 py-2 text-sm text-muted hover:bg-elevated hover:text-foreground">
                {item.label}
              </Link>
            ))}
          </nav>
          <div className="mt-3 flex gap-2">
            {user ? (
              <Link href="/dashboard" className="flex-1"><Button className="w-full">Open dashboard</Button></Link>
            ) : (
              <>
                <Link href="/login" className="flex-1"><Button variant="secondary" className="w-full">Sign in</Button></Link>
                <Link href="/register" className="flex-1"><Button className="w-full">Start for Free</Button></Link>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="border-t border-border bg-surface">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 sm:px-6 md:grid-cols-[1.4fr_1fr_1fr_1fr]">
        <div>
          <Logo />
          <p className="mt-3 max-w-xs text-[13px] leading-relaxed text-muted">
            AI-powered game localization workflows for indie developers, studios, and volunteer translation teams.
          </p>
        </div>
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-subtle">Product</p>
          <ul className="mt-3 space-y-2 text-[13px] text-muted">
            <li><Link href="/#features" className="hover:text-foreground">Features</Link></li>
            <li><Link href="/#formats" className="hover:text-foreground">Supported formats</Link></li>
            <li><Link href="/#arabic" className="hover:text-foreground">Arabic localization</Link></li>
            <li><Link href="/pricing" className="hover:text-foreground">Pricing</Link></li>
          </ul>
        </div>
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-subtle">Account</p>
          <ul className="mt-3 space-y-2 text-[13px] text-muted">
            <li><Link href="/login" className="hover:text-foreground">Sign in</Link></li>
            <li><Link href="/register" className="hover:text-foreground">Create account</Link></li>
            <li><Link href="/forgot-password" className="hover:text-foreground">Reset password</Link></li>
            <li><Link href="/dashboard" className="hover:text-foreground">Dashboard</Link></li>
          </ul>
        </div>
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-subtle">Resources</p>
          <ul className="mt-3 space-y-2 text-[13px] text-muted">
            <li><Link href="/#faq" className="hover:text-foreground">FAQ</Link></li>
            <li><span className="text-subtle">API: /api/docs (debug mode)</span></li>
            <li><span className="text-subtle">Manual mode works without AI keys</span></li>
          </ul>
        </div>
      </div>
      <div className="border-t border-border">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 py-4 text-xs text-subtle sm:flex-row sm:px-6">
          <p>© {new Date().getFullYear()} LocalizeHub. Built for game translators.</p>
          <p>Your files stay in your workspace. AI providers are configured by you.</p>
        </div>
      </div>
    </footer>
  );
}

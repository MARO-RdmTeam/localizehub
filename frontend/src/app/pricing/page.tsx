"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, Check, Minus } from "lucide-react";
import { SiteFooter, SiteHeader } from "@/components/site-chrome";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { PublicPlan } from "@/lib/types";
import { formatNumber } from "@/lib/utils";

const FALLBACK: PublicPlan[] = [
  { key: "free", name: "Free", price: 0, max_projects: 2, max_strings_per_project: 2000, ai_chars_per_month: 5000, max_languages: 2, formats: ["json", "csv", "txt", "po", "yaml"], glossary: false, zip_export: false, team: false, advanced_qa: false, max_members: 1 },
  { key: "indie", name: "Indie", price: 19, max_projects: 15, max_strings_per_project: 20000, ai_chars_per_month: 250000, max_languages: 10, formats: ["json", "csv", "txt", "po", "yaml", "xliff", "resx", "xml"], glossary: true, zip_export: true, team: false, advanced_qa: false, max_members: 1 },
  { key: "studio", name: "Studio", price: 79, max_projects: 100, max_strings_per_project: 200000, ai_chars_per_month: 2000000, max_languages: 50, formats: ["json", "csv", "txt", "po", "yaml", "xliff", "resx", "xml"], glossary: true, zip_export: true, team: true, advanced_qa: true, max_members: 25 },
];

function Cell({ value }: { value: boolean | string | number }) {
  if (typeof value === "boolean") {
    return value ? <Check className="size-4 text-primary" /> : <Minus className="size-4 text-subtle" />;
  }
  return <span className="text-[13px] text-foreground">{value}</span>;
}

export default function PricingPage() {
  const [plans, setPlans] = useState<PublicPlan[]>(FALLBACK);
  const [billingNote, setBillingNote] = useState("");

  useEffect(() => {
    api<PublicPlan[]>("/api/public/plans", { auth: false })
      .then((d) => Array.isArray(d) && d.length && setPlans(d))
      .catch(() => undefined);
  }, []);

  const rows: { label: string; render: (p: PublicPlan) => boolean | string | number }[] = [
    { label: "Projects", render: (p) => p.max_projects },
    { label: "Strings per project", render: (p) => formatNumber(p.max_strings_per_project) },
    { label: "Target languages per project", render: (p) => p.max_languages },
    { label: "AI characters per month", render: (p) => formatNumber(p.ai_chars_per_month) },
    { label: "File formats", render: (p) => `${p.formats.length} formats (${p.formats.map((f) => f.toUpperCase()).join(", ")})` },
    { label: "Manual translation, autosave, history", render: () => true },
    { label: "OpenAI-compatible, LibreTranslate, Google providers", render: () => true },
    { label: "Glossary and locked terms", render: (p) => p.glossary },
    { label: "Glossary import / export", render: (p) => p.glossary },
    { label: "Deterministic QA engine", render: () => true },
    { label: "Arabic RTL editor and Arabic QA checks", render: () => true },
    { label: "ZIP export (many files / languages)", render: (p) => p.zip_export },
    { label: "Team members (Owner, Admin, Translator, Reviewer)", render: (p) => (p.team ? `${p.max_members} seats` : false) },
    { label: "Activity log", render: () => true },
  ];

  return (
    <div className="min-h-screen">
      <SiteHeader />
      <main className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#a78bfa]">Pricing</p>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">Simple plans that scale with your game</h1>
          <p className="mt-3 text-[15px] leading-relaxed text-muted">
            Every plan includes the translation editor, file import/export, QA engine, and Arabic localization tools. Limits are read from the server configuration.
          </p>
        </div>

        <div className="mt-12 grid gap-5 md:grid-cols-3">
          {plans.map((plan) => {
            const featured = plan.key === "indie";
            return (
              <div key={plan.key} className={`flex flex-col rounded-xl border bg-card p-6 ${featured ? "border-primary/60" : "border-border"}`}>
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold">{plan.name}</h2>
                  {featured && <span className="rounded-md bg-primary px-2 py-0.5 text-[11px] font-semibold text-white">Popular</span>}
                </div>
                <p className="mt-1 text-[13px] text-muted">
                  {plan.key === "free" ? "For trying LocalizeHub on a small game." : plan.key === "indie" ? "For solo developers and small projects." : "For studios and volunteer localization teams."}
                </p>
                <div className="mt-5 flex items-baseline gap-1">
                  <span className="text-4xl font-semibold tracking-tight">${plan.price}</span>
                  <span className="text-[13px] text-subtle">/ month</span>
                </div>
                <ul className="mt-5 flex-1 space-y-2 text-[13px] text-muted">
                  <li className="flex gap-2"><Check className="mt-0.5 size-3.5 text-primary" /> {plan.max_projects} projects</li>
                  <li className="flex gap-2"><Check className="mt-0.5 size-3.5 text-primary" /> {formatNumber(plan.max_strings_per_project)} strings per project</li>
                  <li className="flex gap-2"><Check className="mt-0.5 size-3.5 text-primary" /> {plan.max_languages} target languages</li>
                  <li className="flex gap-2"><Check className="mt-0.5 size-3.5 text-primary" /> {formatNumber(plan.ai_chars_per_month)} AI characters per month</li>
                  <li className="flex gap-2"><Check className="mt-0.5 size-3.5 text-primary" /> {plan.glossary ? "Glossary and terminology" : "Manual translation"}</li>
                  <li className="flex gap-2"><Check className="mt-0.5 size-3.5 text-primary" /> {plan.zip_export ? "Multi-file ZIP export" : "Single-file export"}</li>
                  {plan.team && <li className="flex gap-2"><Check className="mt-0.5 size-3.5 text-primary" /> Team collaboration ({plan.max_members} seats)</li>}
                </ul>
                <Link href={`/register?plan=${plan.key}`} className="mt-6">
                  <Button className="w-full" variant={featured ? "default" : "secondary"}>
                    {plan.key === "free" ? "Start for Free" : `Get ${plan.name}`} <ArrowRight className="size-4" />
                  </Button>
                </Link>
              </div>
            );
          })}
        </div>

        <div className="mt-14 overflow-x-auto rounded-xl border border-border bg-card scrollbar-thin">
          <table className="w-full min-w-[720px] border-collapse text-left">
            <thead>
              <tr className="border-b border-border">
                <th className="px-5 py-3 text-[11px] font-semibold uppercase tracking-wider text-subtle">Compare plans</th>
                {plans.map((p) => (
                  <th key={p.key} className="px-5 py-3 text-[13px] font-semibold text-foreground">{p.name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.label} className="border-b border-border/60 last:border-0">
                  <td className="px-5 py-3 text-[13px] text-muted">{row.label}</td>
                  {plans.map((p) => (
                    <td key={p.key} className="px-5 py-3">
                      <Cell value={row.render(p)} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="mt-8 rounded-xl border border-border bg-surface p-5 text-[13px] leading-relaxed text-muted">
          <p className="font-medium text-foreground">About payments</p>
          <p className="mt-1.5">
            LocalizeHub does not process card payments in this deployment. The billing layer is ready for Stripe: when the server has <code className="rounded bg-elevated px-1 font-mono text-xs">STRIPE_SECRET_KEY</code> and price IDs configured, the upgrade button in workspace settings opens a real Stripe Checkout session. Without those values, the API returns a clear “billing not configured” message. No fake payment flow exists.
          </p>
          {billingNote && <p className="mt-2 text-warning">{billingNote}</p>}
          <p className="mt-2 text-subtle">Plan limits on this server are set with the <code className="rounded bg-elevated px-1 font-mono text-xs">PLAN_LIMITS_JSON</code> environment variable. The plan you see here is the live server configuration.</p>
        </div>

        <div className="mt-10 text-center">
          <Link href="/register"><Button>Create your free account <ArrowRight className="size-4" /></Button></Link>
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}

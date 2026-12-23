"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Bot,
  Check,
  FileCode2,
  GitBranch,
  Globe2,
  Keyboard,
  Languages,
  LayoutList,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Users,
  Wand2,
} from "lucide-react";
import { SiteFooter, SiteHeader } from "@/components/site-chrome";
import { EditorPreview } from "@/components/editor-preview";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { PublicPlan } from "@/lib/types";
import { formatNumber } from "@/lib/utils";

const FALLBACK_PLANS: PublicPlan[] = [
  { key: "free", name: "Free", price: 0, max_projects: 2, max_strings_per_project: 2000, ai_chars_per_month: 5000, max_languages: 2, formats: ["json", "csv", "txt", "po", "yaml"], glossary: false, zip_export: false, team: false, advanced_qa: false, max_members: 1 },
  { key: "indie", name: "Indie", price: 19, max_projects: 15, max_strings_per_project: 20000, ai_chars_per_month: 250000, max_languages: 10, formats: ["json", "csv", "txt", "po", "yaml", "xliff", "resx", "xml"], glossary: true, zip_export: true, team: false, advanced_qa: false, max_members: 1 },
  { key: "studio", name: "Studio", price: 79, max_projects: 100, max_strings_per_project: 200000, ai_chars_per_month: 2000000, max_languages: 50, formats: ["json", "csv", "txt", "po", "yaml", "xliff", "resx", "xml"], glossary: true, zip_export: true, team: true, advanced_qa: true, max_members: 25 },
];

const STEPS = [
  { icon: FileCode2, title: "Import your files", text: "Upload JSON, CSV, PO, XLIFF, RESX, XML, YAML or TXT. LocalizeHub finds the real strings and keeps keys, metadata and structure untouched." },
  { icon: Wand2, title: "Translate with AI or by hand", text: "Connect your own AI provider, run batch translation, or write manually. Placeholders, tags and locked glossary terms are protected." },
  { icon: ShieldCheck, title: "Review and run QA", text: "Approve, request changes, and run deterministic checks: missing placeholders, broken tags, terminology, duplicate text, and Arabic RTL issues." },
  { icon: RefreshCw, title: "Export in the original format", text: "Export one language or a ZIP with many languages. Keys, nesting, comments and metadata stay where they were." },
];

const FEATURES = [
  { icon: LayoutList, title: "Three-panel translation editor", text: "Files and filters on the left, source and translation in the middle, glossary, AI suggestions, history and QA notes on the right. Autosave, bulk actions and keyboard shortcuts built in." },
  { icon: Bot, title: "Bring your own AI provider", text: "OpenAI-compatible endpoints (OpenAI, Ollama, LM Studio, Groq, OpenRouter), LibreTranslate, or Google Cloud Translation. Keys are encrypted and never sent to the browser." },
  { icon: Languages, title: "Arabic-first localization", text: "RTL editor and preview, Arabic punctuation checks, digit consistency, kashida detection, and mixed Arabic/English bidi warnings." },
  { icon: Sparkles, title: "Glossary management", text: "Locked terms are replaced during AI translation and checked by QA. Import and export glossaries as CSV or JSON." },
  { icon: ShieldCheck, title: "Deterministic QA engine", text: "No AI needed to find problems. Every finding has a severity, an explanation, and a suggested fix. Rerun after every edit." },
  { icon: FileCode2, title: "Structure-preserving import and export", text: "Each format has its own parser and serializer. Untranslatable metadata is detected, kept, and written back unchanged." },
  { icon: Users, title: "Team workspace with roles", text: "Owner, Admin, Translator, Reviewer. Permission checks run on the backend. Activity logs show who changed what." },
  { icon: GitBranch, title: "Built for large projects", text: "Server-side pagination, virtualized string lists, background AI jobs with progress, and batch processing for tens of thousands of strings." },
];

const FORMATS = [
  { ext: "JSON", name: "JSON", note: "Nested objects, arrays, metadata keys detected" },
  { ext: "CSV", name: "CSV / TSV", note: "Keeps every column, delimiter and quoting" },
  { ext: "PO", name: "Gettext PO", note: "msgctxt, plurals, comments and flags preserved" },
  { ext: "XLIFF", name: "XLIFF 1.2 & 2.0", note: "trans-units, segments, notes, translate=\"no\"" },
  { ext: "RESX", name: ".NET RESX", note: "String resources; typed resources left untouched" },
  { ext: "XML", name: "XML", note: "Comments, attributes, repeated elements, IDs" },
  { ext: "YAML", name: "YAML", note: "Nested mappings and sequences, unicode output" },
  { ext: "TXT", name: "Plain text", note: "Line-by-line strings, comments skipped" },
];

const ARABIC_CHECKS = [
  "Arabic punctuation validation: comma ، semicolon ؛ question mark ؟",
  "Arabic-Indic digits vs Western digits consistency",
  "Kashida (tatweel) detection with a cleaned suggestion",
  "Mixed Arabic/English boundary warnings with bidi isolate hints",
  "Explicit bidi control characters listed by name",
  "Placeholder and formatting tag protection during AI translation",
];

const FAQS = [
  { q: "Do I need a paid AI service to use LocalizeHub?", a: "No. Manual translation, file import, the editor, QA, glossary and export work without any AI provider. AI translation is optional: connect your own OpenAI-compatible endpoint (including local models like Ollama or LM Studio), LibreTranslate, or Google Cloud Translation." },
  { q: "Are my uploaded files safe?", a: "Files are parsed as data and are never executed. API keys are encrypted at rest and never returned to the browser. Your projects are visible only to members of your workspace. Files are sent to an AI provider only when you configure a provider and start a translation." },
  { q: "How does import and export keep my file structure?", a: "Each format has a dedicated parser and serializer. The original file content is stored. On import, LocalizeHub extracts string keys, locators and metadata flags. On export, it re-parses the original file and writes the translation at the same locator, so keys, nesting, comments and untranslated data stay intact." },
  { q: "What makes Arabic localization different in LocalizeHub?", a: "Arabic is treated as a first-class target. The editor switches direction only for the translation content, not the whole interface. The QA engine understands Arabic punctuation, digit systems, kashida and bidi issues, and the platform recommends Arabic fonts for UI and dialogue." },
  { q: "Can my team work together?", a: "Yes, on the Studio plan. Invite members by email, assign Owner, Admin, Translator or Reviewer roles, and every change is checked on the backend and written to the activity log." },
  { q: "What happens to strings I do not translate before export?", a: "Export validation blocks the export and lists every untranslated string. You can choose to export anyway; in that case the original source text is written back to that entry, never an empty value." },
];

function PlanCard({ plan, compact = false }: { plan: PublicPlan; compact?: boolean }) {
  const featured = plan.key === "indie";
  const features = [
    `${plan.max_projects} project${plan.max_projects === 1 ? "" : "s"}`,
    `${formatNumber(plan.max_strings_per_project)} strings per project`,
    `${plan.max_languages} target language${plan.max_languages === 1 ? "" : "s"}`,
    `${formatNumber(plan.ai_chars_per_month)} AI characters / month`,
    `${plan.formats.length} file formats`,
    plan.glossary ? "Glossary and locked terminology" : "No glossary",
    plan.zip_export ? "ZIP export for many files" : "Single-file export",
    plan.team ? `Team collaboration (${plan.max_members} seats)` : "Single user",
    plan.advanced_qa ? "Advanced QA and shared terminology" : "Standard QA engine",
  ];
  return (
    <div className={`relative flex flex-col rounded-xl border bg-card p-6 ${featured ? "border-primary/60 shadow-[0_0_0_1px_rgba(139,92,246,0.25)]" : "border-border"}`}>
      {featured && (
        <span className="absolute -top-3 left-6 rounded-md bg-primary px-2 py-0.5 text-[11px] font-semibold text-white">Most popular</span>
      )}
      <h3 className="text-lg font-semibold text-foreground">{plan.name}</h3>
      <p className="mt-1 text-[13px] text-muted">
        {plan.key === "free" ? "Try the full workflow" : plan.key === "indie" ? "For solo developers" : "For studios and teams"}
      </p>
      <div className="mt-4 flex items-baseline gap-1">
        <span className="text-3xl font-semibold tracking-tight text-foreground">${plan.price}</span>
        <span className="text-[13px] text-subtle">/ month</span>
      </div>
      <ul className={`mt-5 flex-1 space-y-2.5 text-[13px] ${compact ? "hidden sm:block" : ""}`}>
        {features.map((f, i) => (
          <li key={i} className={`flex items-start gap-2 ${f.startsWith("No glossary") ? "text-subtle" : "text-muted"}`}>
            <Check className={`mt-0.5 size-3.5 shrink-0 ${f.startsWith("No ") ? "text-subtle" : "text-primary"}`} />
            <span>{f}</span>
          </li>
        ))}
      </ul>
      <Link href={`/register?plan=${plan.key}`} className="mt-6">
        <Button className="w-full" variant={featured ? "default" : "secondary"}>
          {plan.key === "free" ? "Start for Free" : `Choose ${plan.name}`}
        </Button>
      </Link>
    </div>
  );
}

export default function LandingPage() {
  const [plans, setPlans] = useState<PublicPlan[]>(FALLBACK_PLANS);

  useEffect(() => {
    api<PublicPlan[]>("/api/public/plans", { auth: false })
      .then((data) => {
        if (Array.isArray(data) && data.length) setPlans(data);
      })
      .catch(() => undefined);
  }, []);

  return (
    <div className="min-h-screen">
      <SiteHeader />

      {/* Hero */}
      <section className="relative overflow-hidden border-b border-border">
        <div className="bg-grid pointer-events-none absolute inset-0 opacity-70 [mask-image:radial-gradient(ellipse_at_top,black_30%,transparent_75%)]" />
        <div className="pointer-events-none absolute left-1/2 top-[-20%] h-[420px] w-[720px] -translate-x-1/2 rounded-full bg-primary/20 blur-[120px]" />
        <div className="relative mx-auto max-w-6xl px-4 pb-14 pt-16 sm:px-6 sm:pt-24">
          <div className="mx-auto max-w-3xl text-center">
            <span className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1 text-xs text-muted">
              <span className="size-1.5 rounded-full bg-accent" />
              AI-powered game localization
            </span>
            <h1 className="mt-6 text-4xl font-semibold tracking-tight sm:text-6xl">
              <span className="text-gradient">Your Games. Every Language.</span>
            </h1>
            <p className="mx-auto mt-5 max-w-xl text-base leading-relaxed text-muted sm:text-lg">
              Localize video games faster with AI-powered translation workflows.
            </p>
            <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
              <Link href="/register">
                <Button size="lg" className="w-full sm:w-auto">
                  Start for Free <ArrowRight className="size-4" />
                </Button>
              </Link>
              <Link href="#features">
                <Button size="lg" variant="secondary" className="w-full sm:w-auto">
                  Explore Features
                </Button>
              </Link>
            </div>
            <p className="mt-4 text-xs text-subtle">Manual mode works without any AI key · Bring your own provider · Arabic built in</p>
          </div>
          <div className="relative mx-auto mt-14 max-w-5xl">
            <EditorPreview />
          </div>
        </div>
      </section>

      {/* How it works */}
      <section id="how-it-works" className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#a78bfa]">How it works</p>
          <h2 className="mt-3 text-2xl font-semibold tracking-tight sm:text-3xl">From raw game files to reviewed translations</h2>
          <p className="mt-3 text-[15px] leading-relaxed text-muted">Four steps. Nothing is overwritten, nothing is lost, and you decide when AI is used.</p>
        </div>
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step, i) => (
            <div key={step.title} className="rounded-xl border border-border bg-card p-5">
              <div className="flex items-center justify-between">
                <span className="flex size-9 items-center justify-center rounded-lg border border-primary/30 bg-primary-soft text-[#c4b5fd]">
                  <step.icon className="size-4" />
                </span>
                <span className="font-mono text-xs text-subtle">0{i + 1}</span>
              </div>
              <h3 className="mt-4 text-[15px] font-semibold">{step.title}</h3>
              <p className="mt-2 text-[13px] leading-relaxed text-muted">{step.text}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Features */}
      <section id="features" className="border-y border-border bg-surface">
        <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-accent">Features</p>
            <h2 className="mt-3 text-2xl font-semibold tracking-tight sm:text-3xl">A translation workspace, not a chat box</h2>
            <p className="mt-3 text-[15px] leading-relaxed text-muted">Every feature works on real project data and every limit comes from your plan.</p>
          </div>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {FEATURES.map((f) => (
              <div key={f.title} className="rounded-xl border border-border bg-card p-5 transition-colors hover:border-border-strong">
                <f.icon className="size-5 text-primary" />
                <h3 className="mt-3.5 text-[15px] font-semibold">{f.title}</h3>
                <p className="mt-2 text-[13px] leading-relaxed text-muted">{f.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Formats */}
      <section id="formats" className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#a78bfa]">Supported formats</p>
            <h2 className="mt-3 text-2xl font-semibold tracking-tight sm:text-3xl">Import and export in the format your game uses</h2>
            <p className="mt-3 text-[15px] leading-relaxed text-muted">
              Format-specific parsers and serializers keep keys, nesting, comments and metadata. Non-translatable values are detected and written back unchanged.
            </p>
          </div>
          <Link href="/register" className="shrink-0">
            <Button variant="secondary">Try with your files <ArrowRight className="size-4" /></Button>
          </Link>
        </div>
        <div className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {FORMATS.map((f) => (
            <div key={f.ext} className="rounded-xl border border-border bg-card p-4">
              <div className="flex items-center gap-2">
                <span className="rounded-md border border-border bg-elevated px-2 py-0.5 font-mono text-[11px] text-[#c4b5fd]">{f.ext}</span>
                <span className="text-[13px] font-medium text-foreground">{f.name}</span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-muted">{f.note}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Arabic */}
      <section id="arabic" className="border-y border-border bg-surface">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-20 sm:px-6 lg:grid-cols-2">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-accent">Arabic localization</p>
            <h2 className="mt-3 text-2xl font-semibold tracking-tight sm:text-3xl">Arabic is a first-class target language</h2>
            <p className="mt-3 text-[15px] leading-relaxed text-muted">
              RTL is applied to the translation content and preview only, never to the whole interface. The editor shows direction per string, and QA checks Arabic-specific problems without any AI call.
            </p>
            <ul className="mt-6 space-y-3">
              {ARABIC_CHECKS.map((item) => (
                <li key={item} className="flex items-start gap-2.5 text-[13.5px] text-muted">
                  <Check className="mt-0.5 size-4 shrink-0 text-accent" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
            <div className="mt-6 rounded-lg border border-border bg-card p-4 text-[13px] text-muted">
              <span className="font-medium text-foreground">Recommended fonts:</span> IBM Plex Sans Arabic (UI), Noto Naskh Arabic (dialogue), Cairo and Tajawal (menus). All are open source (SIL OFL).
            </div>
          </div>
          <div className="space-y-4">
            <div className="rounded-xl border border-border bg-card p-5">
              <div className="flex items-center justify-between text-xs text-subtle">
                <span className="font-mono">quest.accept</span>
                <span className="rounded border border-success/30 bg-success/10 px-1.5 py-0.5 text-[10px] text-success">RTL preview</span>
              </div>
              <div className="mt-3 rounded-lg border border-border bg-background px-4 py-4">
                <p dir="ltr" className="text-[13px] leading-relaxed text-muted">Accept the quest from <span className="font-mono text-[12px] text-[#c4b5fd]">{"{npc_name}"}</span> and travel to the northern gate.</p>
                <div dir="rtl" lang="ar" className="font-arabic mt-4 border-t border-border pt-4 text-[19px] leading-loose text-foreground">
                  اقبل المهمة من <span className="rounded bg-primary-soft px-1 font-mono text-[13px] text-[#c4b5fd]">{"{npc_name}"}</span> وتوجّه إلى البوابة الشمالية.
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-[11px]">
                <span className="rounded-md border border-warning/30 bg-warning/10 px-1.5 py-0.5 text-warning">Check: Latin comma used</span>
                <span className="rounded-md border border-success/30 bg-success/10 px-1.5 py-0.5 text-success">Placeholder {"{npc_name}"} ✓</span>
                <span className="rounded-md border border-border bg-elevated px-1.5 py-0.5 text-muted">Direction: rtl</span>
              </div>
            </div>
            <div className="rounded-xl border border-border bg-card p-5">
              <p className="text-xs font-semibold uppercase tracking-wider text-subtle">QA finding example</p>
              <div className="mt-3 rounded-lg border border-danger/25 bg-danger-soft/60 p-3">
                <p className="text-[13px] font-medium text-danger">Missing placeholder: {"{count}"}</p>
                <p className="mt-1 text-xs text-muted">Source: “You found {"{count}"} coins.” → Suggestion: add {"{count}"} exactly as in the source.</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Pricing */}
      <section id="pricing" className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#a78bfa]">Pricing</p>
          <h2 className="mt-3 text-2xl font-semibold tracking-tight sm:text-3xl">Start free. Upgrade when your project grows.</h2>
          <p className="mt-3 text-[15px] leading-relaxed text-muted">All limits are configurable on the server. No card is needed to create an account.</p>
        </div>
        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {plans.map((p) => (
            <PlanCard key={p.key} plan={p} />
          ))}
        </div>
        <p className="mt-5 text-xs text-subtle">
          Need the full detail? <Link href="/pricing" className="text-[#a78bfa] hover:underline">Compare plans on the pricing page</Link>.
        </p>
      </section>

      {/* FAQ */}
      <section id="faq" className="border-t border-border bg-surface">
        <div className="mx-auto max-w-3xl px-4 py-20 sm:px-6">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-accent">FAQ</p>
          <h2 className="mt-3 text-2xl font-semibold tracking-tight sm:text-3xl">Questions before you start</h2>
          <div className="mt-8 space-y-3">
            {FAQS.map((f) => (
              <details key={f.q} className="group rounded-xl border border-border bg-card px-5 py-4 open:border-border-strong">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 text-[14.5px] font-medium text-foreground">
                  {f.q}
                  <span className="text-subtle transition-transform group-open:rotate-45">+</span>
                </summary>
                <p className="mt-3 text-[13.5px] leading-relaxed text-muted">{f.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <div className="relative overflow-hidden rounded-2xl border border-primary/30 bg-gradient-to-br from-[#171130] via-card to-[#0e1a22] px-6 py-10 text-center sm:px-12">
          <Globe2 className="mx-auto size-7 text-[#a78bfa]" />
          <h2 className="mt-4 text-2xl font-semibold tracking-tight sm:text-3xl">Ship your game in every language</h2>
          <p className="mx-auto mt-2 max-w-lg text-sm text-muted">Create a free account, import your first file, and see your strings in the editor in under a minute.</p>
          <div className="mt-6 flex flex-col justify-center gap-3 sm:flex-row">
            <Link href="/register"><Button size="lg">Start for Free <ArrowRight className="size-4" /></Button></Link>
            <Link href="/pricing"><Button size="lg" variant="secondary">View pricing</Button></Link>
          </div>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-xs text-subtle">
            <span className="inline-flex items-center gap-1.5"><Keyboard className="size-3.5" /> Keyboard-friendly editor</span>
            <span className="inline-flex items-center gap-1.5"><ShieldCheck className="size-3.5" /> Files never executed</span>
            <span className="inline-flex items-center gap-1.5"><Sparkles className="size-3.5" /> Works without AI keys</span>
          </div>
        </div>
      </section>

      <SiteFooter />
    </div>
  );
}

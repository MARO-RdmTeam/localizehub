"use client";

import { CheckCircle2, Languages, Sparkles, TriangleAlert, Wand2 } from "lucide-react";

const ROWS = [
  { key: "menu.start", source: "Start Game", target: "ابدأ اللعبة", status: "Approved", tone: "success" },
  { key: "dialogue.merchant.greet", source: "Welcome, traveler! I have {count} potions left.", target: "أهلاً بك أيها المسافر! لديّ {count} جرعة متبقية.", status: "In Review", tone: "warning" },
  { key: "item.sword.desc", source: "A sturdy <b>Iron Sword</b> forged in the north.", target: "سيف حديدي متين صُنع في الشمال.", status: "AI Draft", tone: "accent" },
  { key: "hud.health", source: "Health: %d / %d", target: "الصحة: %d / %d", status: "Approved", tone: "success" },
];

const toneClasses: Record<string, string> = {
  success: "bg-success/10 text-success border-success/30",
  warning: "bg-warning/10 text-warning border-warning/30",
  accent: "bg-accent-soft text-accent border-accent/30",
};

export function EditorPreview() {
  return (
    <div className="glow-primary overflow-hidden rounded-2xl border border-border bg-surface text-left">
      <div className="flex items-center gap-2 border-b border-border bg-card px-4 py-2.5">
        <span className="size-2.5 rounded-full bg-[#3f3f4a]" />
        <span className="size-2.5 rounded-full bg-[#3f3f4a]" />
        <span className="size-2.5 rounded-full bg-[#3f3f4a]" />
        <div className="ml-3 flex items-center gap-2 rounded-md border border-border bg-surface px-2.5 py-1 text-[11px] text-muted">
          <Languages className="size-3 text-primary" />
          <span>Starfall Chronicles</span>
          <span className="text-subtle">/</span>
          <span>menu.json</span>
          <span className="text-subtle">/</span>
          <span className="text-foreground">Arabic (ar)</span>
        </div>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-[180px_1fr_210px]">
        {/* Left panel */}
        <div className="hidden border-r border-border p-3 md:block">
          <p className="px-1.5 text-[10px] font-semibold uppercase tracking-wider text-subtle">Files</p>
          <div className="mt-2 space-y-0.5 text-[12px]">
            {["menu.json", "dialogue.json", "items.json", "ui.csv"].map((f, i) => (
              <div key={f} className={`flex items-center justify-between rounded-md px-2 py-1.5 ${i === 0 ? "bg-primary-soft text-[#d8ccff]" : "text-muted"}`}>
                <span className="truncate">{f}</span>
                <span className="text-[10px] text-subtle">{i === 0 ? "42" : i === 1 ? "318" : i === 2 ? "96" : "54"}</span>
              </div>
            ))}
          </div>
          <p className="mt-5 px-1.5 text-[10px] font-semibold uppercase tracking-wider text-subtle">Status</p>
          <div className="mt-2 space-y-0.5 text-[12px] text-muted">
            <div className="flex items-center justify-between rounded-md bg-elevated px-2 py-1.5 text-foreground"><span>All strings</span><span className="text-[10px]">510</span></div>
            <div className="flex items-center justify-between px-2 py-1.5"><span>Untranslated</span><span className="text-[10px] text-subtle">64</span></div>
            <div className="flex items-center justify-between px-2 py-1.5"><span>In review</span><span className="text-[10px] text-subtle">88</span></div>
            <div className="flex items-center justify-between px-2 py-1.5"><span>Approved</span><span className="text-[10px] text-subtle">342</span></div>
          </div>
        </div>
        {/* Main panel */}
        <div className="min-w-0">
          <div className="border-b border-border p-4">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] text-muted">dialogue.merchant.greet</span>
              <span className="inline-flex items-center gap-1 rounded-md border border-warning/30 bg-warning/10 px-2 py-0.5 text-[10px] font-medium text-warning">
                In Review
              </span>
            </div>
            <p className="mt-3 text-[13px] leading-relaxed text-foreground">
              Welcome, traveler! I have <span className="rounded bg-primary-soft px-1 font-mono text-[12px] text-[#c4b5fd]">{"{count}"}</span> potions left.
            </p>
            <div dir="rtl" className="font-arabic mt-3 rounded-lg border border-primary/40 bg-background px-3 py-2.5 text-[15px] leading-loose text-foreground">
              أهلاً بك أيها المسافر! لديّ <span className="rounded bg-primary-soft px-1 font-mono text-[12px] text-[#c4b5fd]">{"{count}"}</span> جرعة متبقية.
            </div>
            <div className="mt-2.5 flex items-center gap-2 text-[11px] text-subtle">
              <CheckCircle2 className="size-3.5 text-success" /> Auto-saved · placeholders preserved
            </div>
          </div>
          <div className="divide-y divide-border/60">
            {ROWS.map((row, i) => (
              <div key={row.key} className={`px-4 py-2.5 ${i === 1 ? "bg-elevated/60" : ""}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-mono text-[10.5px] text-subtle">{row.key}</span>
                  <span className={`shrink-0 rounded border px-1.5 py-px text-[9.5px] font-medium ${toneClasses[row.tone]}`}>{row.status}</span>
                </div>
                <div className="mt-1 grid gap-1 sm:grid-cols-2">
                  <p className="truncate text-[12px] text-muted">{row.source}</p>
                  <p dir="rtl" className="font-arabic truncate text-right text-[13px] text-foreground">{row.target}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
        {/* Right panel */}
        <div className="hidden border-l border-border p-3 md:block">
          <div className="rounded-lg border border-border bg-card p-2.5">
            <p className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-subtle"><Sparkles className="size-3 text-primary" /> AI suggestion</p>
            <p dir="rtl" className="font-arabic mt-2 text-[13px] leading-relaxed text-foreground">أهلاً بك يا مسافر! بقي لديّ {"{count}"} جرعة.</p>
            <button className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-md bg-primary/90 py-1.5 text-[11px] font-medium text-white">
              <Wand2 className="size-3" /> Apply suggestion
            </button>
          </div>
          <div className="mt-3 rounded-lg border border-border bg-card p-2.5">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-subtle">Glossary</p>
            <div className="mt-2 space-y-1.5 text-[12px]">
              <div className="flex items-center justify-between gap-2"><span className="text-muted">Potion</span><span dir="rtl" className="font-arabic text-foreground">جرعة</span></div>
              <div className="flex items-center justify-between gap-2"><span className="text-muted">Traveler</span><span dir="rtl" className="font-arabic text-foreground">مسافر</span></div>
            </div>
          </div>
          <div className="mt-3 rounded-lg border border-warning/25 bg-warning/5 p-2.5">
            <p className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-warning"><TriangleAlert className="size-3" /> QA note</p>
            <p className="mt-1.5 text-[11.5px] leading-relaxed text-muted">Approved glossary term <span className="text-foreground">Potion → جرعة</span> applied.</p>
          </div>
        </div>
      </div>
    </div>
  );
}

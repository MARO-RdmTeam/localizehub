import Link from "next/link";
import { Logo } from "@/components/logo";

export function AuthShell({
  title,
  description,
  children,
  footer,
}: {
  title: string;
  description?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center px-4 py-10">
      <div className="bg-grid pointer-events-none absolute inset-0 opacity-50 [mask-image:radial-gradient(ellipse_at_center,black_20%,transparent_70%)]" />
      <div className="pointer-events-none absolute left-1/2 top-0 h-[300px] w-[560px] -translate-x-1/2 rounded-full bg-primary/15 blur-[110px]" />
      <div className="relative w-full max-w-[420px]">
        <div className="mb-6 flex justify-center">
          <Logo />
        </div>
        <div className="animate-in rounded-xl border border-border bg-card p-6 shadow-2xl sm:p-7">
          <h1 className="text-lg font-semibold tracking-tight text-foreground">{title}</h1>
          {description && <p className="mt-1.5 text-[13px] leading-relaxed text-muted">{description}</p>}
          <div className="mt-5">{children}</div>
        </div>
        {footer && <div className="mt-5 text-center text-[13px] text-muted">{footer}</div>}
        <p className="mt-6 text-center text-xs text-subtle">
          <Link href="/" className="hover:text-muted">← Back to home</Link>
        </p>
      </div>
    </div>
  );
}

export function FormError({ message }: { message?: string | null }) {
  if (!message) return null;
  return (
    <div className="rounded-lg border border-danger/30 bg-danger-soft px-3 py-2.5 text-[13px] leading-relaxed text-danger" role="alert">
      {message}
    </div>
  );
}

export function FormSuccess({ message }: { message?: string | null }) {
  if (!message) return null;
  return (
    <div className="rounded-lg border border-success/30 bg-success/10 px-3 py-2.5 text-[13px] leading-relaxed text-success" role="status">
      {message}
    </div>
  );
}

"use client";

import { AlertTriangle, CheckCircle2, CircleDashed, Info, Loader2, XCircle } from "lucide-react";
import Link from "next/link";
import { ApiError } from "@/lib/api";

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

type Variant = "primary" | "secondary" | "ghost" | "danger" | "accent";

const variants: Record<Variant, string> = {
  primary: "bg-primary text-white hover:bg-primary-deep border-primary",
  secondary: "bg-content text-primary border-line hover:border-primary hover:bg-primary-soft",
  ghost: "bg-transparent text-primary border-transparent hover:bg-primary-soft",
  danger: "bg-content text-error border-error/40 hover:bg-error-soft",
  accent: "bg-accent text-primary-deep border-accent hover:brightness-95",
};

export function Button({
  variant = "primary",
  size = "md",
  busy,
  className,
  children,
  disabled,
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" | "lg"; busy?: boolean }) {
  return (
    <button
      {...rest}
      disabled={disabled || busy}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-md border font-medium transition-colors",
        "disabled:cursor-not-allowed disabled:opacity-55",
        size === "sm" && "h-8 px-3 text-sm",
        size === "md" && "h-10 px-4 text-[15px]",
        size === "lg" && "h-12 px-5 text-base",
        variants[variant],
        className,
      )}
    >
      {busy && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function ButtonLink({
  href,
  variant = "primary",
  size = "md",
  className,
  children,
}: {
  href: string;
  variant?: Variant;
  size?: "sm" | "md" | "lg";
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-md border font-medium transition-colors",
        size === "sm" && "h-8 px-3 text-sm",
        size === "md" && "h-10 px-4 text-[15px]",
        size === "lg" && "h-12 px-5 text-base",
        variants[variant],
        className,
      )}
    >
      {children}
    </Link>
  );
}

type Tone = "neutral" | "primary" | "success" | "warning" | "error" | "accent";

const tones: Record<Tone, string> = {
  neutral: "bg-soft text-ink border-line",
  primary: "bg-primary-soft text-primary border-primary/20",
  success: "bg-success-soft text-success border-success/25",
  warning: "bg-warning-soft text-warning-ink border-warning/30",
  error: "bg-error-soft text-error border-error/25",
  accent: "bg-accent-soft text-accent-ink border-accent/40",
};

export function Badge({
  tone = "neutral",
  children,
  className,
  title,
}: {
  tone?: Tone;
  children: React.ReactNode;
  className?: string;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={cx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-sm border px-1.5 py-0.5 text-xs font-medium leading-4",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

export function DemoBadge() {
  return (
    <Badge tone="accent" title="Original practice content written for this demonstration; not official exam material">
      Demo data
    </Badge>
  );
}

const coverage: Record<string, { tone: Tone; label: string; icon: React.ReactNode }> = {
  VERIFIED: { tone: "success", label: "Verified", icon: <CheckCircle2 className="size-3" aria-hidden /> },
  PARTIALLY_AVAILABLE: {
    tone: "warning",
    label: "Partially available",
    icon: <CircleDashed className="size-3" aria-hidden />,
  },
  NOT_AVAILABLE: { tone: "neutral", label: "Not available", icon: <XCircle className="size-3" aria-hidden /> },
  UNDER_REVIEW: { tone: "primary", label: "Under review", icon: <CircleDashed className="size-3" aria-hidden /> },
  NOT_YET_IMPORTED: { tone: "neutral", label: "Not yet imported", icon: <CircleDashed className="size-3" aria-hidden /> },
  EXTRACTION_FAILED: { tone: "error", label: "Extraction failed", icon: <XCircle className="size-3" aria-hidden /> },
};

export function CoverageBadge({ status }: { status: string }) {
  const c = coverage[status] ?? { tone: "neutral" as Tone, label: status.replaceAll("_", " ").toLowerCase(), icon: null };
  return (
    <Badge tone={c.tone}>
      {c.icon}
      {c.label}
    </Badge>
  );
}

export function Card({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cx("rounded-lg border border-line bg-content", className)}>{children}</div>;
}

export function Section({
  title,
  description,
  action,
  children,
  className,
}: {
  title: string;
  description?: React.ReactNode;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cx("space-y-4", className)}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="font-serif text-xl font-semibold text-primary-deep">{title}</h2>
          {description && <p className="mt-1 text-sm text-muted">{description}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: React.ReactNode;
  title: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <div className="border-b border-line bg-content">
      <div className="mx-auto flex max-w-6xl flex-wrap items-end justify-between gap-4 px-4 py-7 sm:px-6">
        <div className="min-w-0">
          {eyebrow && <div className="mb-2 flex flex-wrap items-center gap-2 text-sm text-muted">{eyebrow}</div>}
          <h1 className="font-serif text-2xl font-semibold text-primary-deep sm:text-3xl">{title}</h1>
          {description && <p className="measure mt-2 text-muted">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </div>
  );
}

export function Container({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cx("mx-auto max-w-6xl px-4 py-8 sm:px-6", className)}>{children}</div>;
}

export function Notice({
  tone = "info",
  title,
  children,
}: {
  tone?: "info" | "warning" | "error" | "success";
  title?: string;
  children?: React.ReactNode;
}) {
  const style = {
    info: ["border-primary/20 bg-primary-soft text-primary-deep", <Info key="i" className="size-4 shrink-0" />],
    warning: [
      "border-warning/40 bg-warning-soft text-warning-ink",
      <AlertTriangle key="w" className="size-4 shrink-0" />,
    ],
    error: ["border-error/30 bg-error-soft text-error", <XCircle key="e" className="size-4 shrink-0" />],
    success: ["border-success/30 bg-success-soft text-success", <CheckCircle2 key="s" className="size-4 shrink-0" />],
  }[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={cx("flex gap-3 rounded-md border p-3 text-sm", style[0] as string)}>
      <span className="mt-0.5" aria-hidden>
        {style[1]}
      </span>
      <div className="min-w-0">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={title ? "mt-0.5" : ""}>{children}</div>}
      </div>
    </div>
  );
}

export function ErrorNotice({ error, retry }: { error: unknown; retry?: () => void }) {
  const e = error instanceof ApiError ? error : null;
  return (
    <Notice tone="error" title={e?.title ?? "Something went wrong"}>
      <p>{e?.detail ?? (e ? null : String((error as Error)?.message ?? error))}</p>
      {retry && (
        <button onClick={retry} className="mt-1 font-medium underline underline-offset-2">
          Try again
        </button>
      )}
    </Notice>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line bg-content px-6 py-10 text-center">
      <p className="font-medium text-ink">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-md text-sm text-muted">{children}</div>}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("skeleton", className)} aria-hidden />;
}

export function Loading({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-3" role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-16 w-full" />
      ))}
    </div>
  );
}

export function Field({
  label,
  hint,
  error,
  children,
  htmlFor,
}: {
  label: string;
  hint?: React.ReactNode;
  error?: string;
  children: React.ReactNode;
  htmlFor: string;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-sm font-medium text-ink">
        {label}
      </label>
      {children}
      {hint && !error && <p className="text-xs text-muted">{hint}</p>}
      {error && (
        <p className="text-xs font-medium text-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export const inputClass =
  "block w-full rounded-md border border-line bg-content px-3 py-2 text-[15px] text-ink placeholder:text-muted/70 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20 disabled:bg-soft";

export function Stat({ label, value, note }: { label: string; value: React.ReactNode; note?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-line bg-content p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 font-serif text-2xl font-semibold tabular-nums text-primary-deep">{value}</p>
      {note && <p className="mt-1 text-xs text-muted">{note}</p>}
    </div>
  );
}

export function Table({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={cx("overflow-x-auto rounded-lg border border-line bg-content", className)}>
      <table className="w-full border-collapse text-sm">{children}</table>
    </div>
  );
}

export function Th({ children, className }: { children?: React.ReactNode; className?: string }) {
  return (
    <th
      scope="col"
      className={cx("border-b border-line bg-soft/60 px-3 py-2 text-left text-xs font-semibold text-muted", className)}
    >
      {children}
    </th>
  );
}

export function Td({ children, className }: { children?: React.ReactNode; className?: string }) {
  return <td className={cx("border-b border-line/70 px-3 py-2.5 align-top", className)}>{children}</td>;
}

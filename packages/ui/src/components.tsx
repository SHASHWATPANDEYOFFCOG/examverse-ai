/*
 * Foundation components (DESIGN_SYSTEM §7.1). Tokens only; every interactive component has visible focus,
 * disabled (with reason) and loading states. Colour is never the only signal: banners and status labels carry a
 * glyph and text.
 */
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { clsx, type ClassValue } from "clsx";
import {
  forwardRef,
  useId,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
} from "react";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

const buttonStyles = cva(
  "inline-flex items-center justify-center gap-2 rounded-md font-medium transition-colors duration-[120ms] ease-standard " +
    "disabled:cursor-not-allowed aria-disabled:cursor-not-allowed aria-disabled:opacity-60 disabled:opacity-60 " +
    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus",
  {
    variants: {
      variant: {
        primary: "bg-primary-solid text-on-primary hover:bg-primary-deep",
        secondary: "border border-primary bg-content text-primary hover:bg-soft",
        tertiary: "text-primary underline-offset-4 hover:underline",
        danger: "bg-error text-on-error hover:opacity-90",
      },
      size: {
        sm: "min-h-9 px-3 text-sm",
        md: "min-h-11 px-4 text-base",
        lg: "min-h-12 px-5 text-base",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonStyles> {
  asChild?: boolean;
  loading?: boolean;
  loadingText?: string;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { className, variant, size, asChild, loading, loadingText = "Working…", children, disabled, ...props },
  ref,
) {
  const Comp = asChild ? Slot : "button";
  return (
    <Comp
      ref={ref}
      className={cn(buttonStyles({ variant, size }), className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading ? (
        <>
          <Spinner />
          <span>{loadingText}</span>
        </>
      ) : (
        children
      )}
    </Comp>
  );
});

export function Spinner({ label }: { label?: string }) {
  return (
    <span
      role={label ? "status" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className="inline-block size-4 animate-spin rounded-full border-2 border-current border-r-transparent"
    />
  );
}

interface FieldProps {
  label: string;
  hint?: ReactNode;
  error?: string;
  children: (ids: { id: string; describedBy: string | undefined; invalid: boolean }) => ReactNode;
}

/** Label always visible; hint and error linked with aria-describedby; error announced politely. */
export function Field({ label, hint, error, children }: FieldProps) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium text-text">
        {label}
      </label>
      {hint ? (
        <p id={hintId} className="text-sm text-muted">
          {hint}
        </p>
      ) : null}
      {children({ id, describedBy, invalid: Boolean(error) })}
      <p id={errorId} className="min-h-0 text-sm text-error" aria-live="polite">
        {error ? (
          <>
            <span aria-hidden="true">✕ </span>
            {error}
          </>
        ) : null}
      </p>
    </div>
  );
}

const controlBase =
  "w-full rounded-sm border border-border-strong bg-content px-3 py-2 text-base text-text " +
  "placeholder:text-muted disabled:cursor-not-allowed disabled:bg-soft aria-invalid:border-error " +
  "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input(
  { className, ...props },
  ref,
) {
  return <input ref={ref} className={cn(controlBase, "min-h-11", className)} {...props} />;
});

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select(
  { className, children, ...props },
  ref,
) {
  return (
    <select ref={ref} className={cn(controlBase, "min-h-11", className)} {...props}>
      {children}
    </select>
  );
});

export function Checkbox({
  label,
  description,
  error,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: ReactNode; description?: ReactNode; error?: string | null }) {
  const id = useId();
  const describedBy = [description ? `${id}-d` : null, error ? `${id}-e` : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-start gap-3">
        <input
          id={id}
          type="checkbox"
          className="mt-1 size-5 shrink-0 accent-[var(--ev-primary-solid)]"
          aria-describedby={describedBy}
          aria-invalid={error ? true : undefined}
          {...props}
        />
        <div>
          <label htmlFor={id} className="text-base text-text">
            {label}
          </label>
          {description ? (
            <p id={`${id}-d`} className="text-sm text-muted">
              {description}
            </p>
          ) : null}
        </div>
      </div>
      {error ? (
        <p id={`${id}-e`} className="text-sm text-error" role="alert">
          <span aria-hidden="true">✕ </span>
          {error}
        </p>
      ) : null}
    </div>
  );
}

type Tone = "info" | "success" | "warning" | "error";
const toneGlyph: Record<Tone, string> = { info: "i", success: "✓", warning: "!", error: "✕" };
const toneStyle: Record<Tone, string> = {
  info: "border-l-primary",
  success: "border-l-success",
  warning: "border-l-warning",
  error: "border-l-error",
};

export function Banner({
  tone = "info",
  title,
  children,
  action,
  role,
}: {
  tone?: Tone;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
  role?: "status" | "alert";
}) {
  return (
    <div
      role={role ?? (tone === "error" ? "alert" : "status")}
      className={cn("flex gap-3 rounded-md border border-border border-l-4 bg-content p-4", toneStyle[tone])}
    >
      <span
        aria-hidden="true"
        className="mt-0.5 inline-flex size-5 shrink-0 items-center justify-center rounded-sm border border-current text-xs font-semibold"
      >
        {toneGlyph[tone]}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <p className="font-semibold text-text">{title}</p>
        {children ? <div className="text-sm text-text">{children}</div> : null}
        {action ? <div className="mt-2">{action}</div> : null}
      </div>
    </div>
  );
}

export function Skeleton({ className, label = "Loading" }: { className?: string; label?: string }) {
  return (
    <div role="status" aria-label={label} className={cn("rounded-sm bg-soft", className)}>
      <span className="sr-only">{label}…</span>
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-2 border-y border-border py-8">
      <p className="text-lg font-semibold text-text">{title}</p>
      {children ? <div className="max-w-prose text-muted-page">{children}</div> : null}
      {action}
    </div>
  );
}

export function ErrorState({
  title = "Something went wrong",
  message,
  requestId,
  onRetry,
  retryLabel = "Try again",
  referenceLabel = "Reference for support",
}: {
  title?: string;
  message?: string;
  requestId?: string | null;
  onRetry?: () => void;
  /** Labels default to English; translated pages pass their own. */
  retryLabel?: string;
  referenceLabel?: string;
}) {
  return (
    <Banner
      tone="error"
      title={title}
      action={
        onRetry ? (
          <Button variant="secondary" size="sm" onClick={onRetry}>
            {retryLabel}
          </Button>
        ) : undefined
      }
    >
      {message ? <p>{message}</p> : null}
      {requestId ? (
        <p className="mt-1 text-muted">
          {referenceLabel}: <code className="font-mono">{requestId}</code>
        </p>
      ) : null}
    </Banner>
  );
}

const statusGlyph = { ok: "●", pending: "◐", blocked: "✕", neutral: "○" } as const;
const statusColour = { ok: "text-success", pending: "text-warning-text", blocked: "text-error", neutral: "text-muted" };

export function StatusLabel({ status, children }: { status: keyof typeof statusGlyph; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-sm border border-border px-2 py-0.5 text-sm font-medium">
      <span aria-hidden="true" className={statusColour[status]}>
        {statusGlyph[status]}
      </span>
      <span className="text-text">{children}</span>
    </span>
  );
}

export function DemoDataLabel() {
  return (
    <span className="inline-flex items-center gap-1 rounded-sm border border-accent-text bg-accent px-2 py-0.5 text-sm font-medium text-on-accent">
      <span aria-hidden="true">◆</span> Demo data
    </span>
  );
}

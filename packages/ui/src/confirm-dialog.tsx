"use client";

import { useEffect, useId, useLayoutEffect, useRef, type ReactNode } from "react";

import { Banner, Button } from "./components";

export interface ConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** States the subject: "Suspend Asha Verma?" */
  title: string;
  /** States the consequence in plain words: what happens, to whom, and whether it can be undone. */
  description: ReactNode;
  confirmLabel: string;
  cancelLabel: string;
  tone?: "danger" | "primary";
  onConfirm: () => void;
  pending?: boolean;
  pendingLabel?: string;
  /** Why confirm is unavailable (shown under the actions and linked to the button). */
  confirmBlockedReason?: string | null;
  error?: string | null;
  /** Extra inputs the action needs (a password for re-authentication, a reason). */
  children?: ReactNode;
}

/**
 * Confirmation for irreversible or high-impact actions (DESIGN_SYSTEM §7.1 AlertDialog), built on the native modal
 * `<dialog>`: the page behind is inert, Escape cancels, and focus returns to the control that opened it. A native
 * dialog needs no injected styles, so it works under the nonce-only style CSP (ADR-032).
 */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel,
  cancelLabel,
  tone = "danger",
  onConfirm,
  pending = false,
  pendingLabel,
  confirmBlockedReason,
  error,
  children,
}: ConfirmDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  const blockedId = `${id}-blocked`;

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  // Callers usually unmount the dialog when it closes. Removing an open <dialog> skips the browser's focus return, so
  // close it first: layout-effect cleanups run before React removes the element.
  useLayoutEffect(() => {
    const dialog = ref.current;
    return () => {
      if (dialog?.open) dialog.close();
    };
  }, []);

  return (
    <dialog
      ref={ref}
      role="alertdialog"
      aria-modal="true"
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-desc`}
      onClose={() => onOpenChange(false)}
      onCancel={(e) => {
        if (pending) e.preventDefault(); // keep the dialog while the action is in flight
      }}
      className="m-auto w-11/12 max-w-lg rounded-md border border-border bg-content p-0 text-text backdrop:bg-primary-deep/60"
    >
      {open ? (
        <form
          method="dialog"
          className="flex flex-col gap-4 p-6"
          onSubmit={(e) => {
            e.preventDefault();
            if (!pending && !confirmBlockedReason) onConfirm();
          }}
        >
          <h2 id={`${id}-title`} className="text-lg font-semibold">
            {title}
          </h2>
          <div id={`${id}-desc`} className="text-base">
            {description}
          </div>
          {children}
          {error ? <Banner tone="error" title={error} /> : null}
          <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
            <Button
              type="button"
              variant="secondary"
              autoFocus={!children}
              disabled={pending}
              // Close through the element so the browser returns focus to the opener; onClose then tells the caller.
              onClick={() => ref.current?.close()}
            >
              {cancelLabel}
            </Button>
            <Button
              type="submit"
              variant={tone}
              loading={pending}
              loadingText={pendingLabel}
              disabled={Boolean(confirmBlockedReason)}
              aria-describedby={confirmBlockedReason ? blockedId : undefined}
            >
              {confirmLabel}
            </Button>
          </div>
          {confirmBlockedReason ? (
            <p id={blockedId} className="text-sm text-muted">
              {confirmBlockedReason}
            </p>
          ) : null}
        </form>
      ) : null}
    </dialog>
  );
}

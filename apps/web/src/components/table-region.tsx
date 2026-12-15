import type { ReactNode } from "react";

/**
 * Wrapper for a table that may scroll sideways on a narrow screen. As a labelled, focusable region it can be
 * scrolled with the keyboard and is announced by name (WCAG 2.1.1, axe scrollable-region-focusable).
 */
export function TableRegion({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className="overflow-x-auto">
      {children}
    </div>
  );
}

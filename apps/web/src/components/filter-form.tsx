import type { ReactNode } from "react";

/*
 * The one place a GET form is allowed (src/lib/__tests__/forms.test.ts). Public search and filter forms on
 * server-rendered pages: they work before JavaScript loads, their URLs can be shared, and they carry no personal or
 * secret fields (the test refuses password and email inputs in any file that uses this component).
 */
export function FilterForm({
  label,
  role,
  className,
  children,
}: {
  label: string;
  role?: "search";
  className?: string;
  children: ReactNode;
}) {
  return (
    <form method="get" data-filter-form="" role={role} aria-label={label} className={className}>
      {children}
    </form>
  );
}

export function FilterSubmit({ children }: { children: ReactNode }) {
  return (
    <button
      type="submit"
      className="min-h-11 rounded-md bg-primary-solid px-4 font-medium text-on-primary hover:bg-primary-deep focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
    >
      {children}
    </button>
  );
}

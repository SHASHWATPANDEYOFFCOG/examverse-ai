import { cn } from "@examverse/ui";
import type { ReactNode } from "react";

export function PageContainer({ children, narrow }: { children: ReactNode; narrow?: boolean }) {
  return (
    <div className={cn("mx-auto w-full px-4 py-8 md:px-6 md:py-12", narrow ? "max-w-[560px]" : "max-w-[1200px]")}>
      {children}
    </div>
  );
}

export function PageTitle({ children, lead }: { children: ReactNode; lead?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-2">
      <h1 className="text-2xl font-semibold leading-tight text-text md:text-[32px]">{children}</h1>
      {lead ? <p className="max-w-prose text-muted-page">{lead}</p> : null}
    </div>
  );
}

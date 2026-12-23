"use client";

import { useRequireAuth } from "@/lib/hooks";
import type { Role } from "@/lib/types";
import { Container, Loading, Notice } from "./ui";

/** Renders children only for a signed-in user (with the role, if given). */
export function Gate({ role, children }: { role?: Role; children: React.ReactNode }) {
  const { ready, forbidden } = useRequireAuth(role);
  if (forbidden) {
    return (
      <Container>
        <Notice tone="warning" title="Not available for your account">
          This area is for the editorial team.
        </Notice>
      </Container>
    );
  }
  if (!ready) {
    return (
      <Container>
        <Loading rows={4} />
      </Container>
    );
  }
  return <>{children}</>;
}

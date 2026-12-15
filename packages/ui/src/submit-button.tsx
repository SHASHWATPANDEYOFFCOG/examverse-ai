"use client";

import { forwardRef, useSyncExternalStore } from "react";

import { Button, type ButtonProps } from "./components";

const subscribeNothing = () => () => {};

/** False in the server render and during hydration, true once React owns the page. */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    subscribeNothing,
    () => true,
    () => false,
  );
}

/**
 * The only submit button forms may use. It stays disabled until the page has hydrated, so a click (or Enter in a
 * field) can never fall through to the browser's native form submission, which would send the fields, passwords
 * included, as a plain request before the JavaScript handler exists.
 */
export const SubmitButton = forwardRef<HTMLButtonElement, Omit<ButtonProps, "type" | "asChild">>(function SubmitButton(
  { disabled, ...props },
  ref,
) {
  const hydrated = useHydrated();
  return <Button ref={ref} type="submit" disabled={disabled || !hydrated} {...props} />;
});

import { render, screen } from "@testing-library/react";
import { renderToString } from "react-dom/server";

import { SubmitButton } from "../submit-button";

describe("SubmitButton", () => {
  it("is disabled in the server render, so a click before hydration cannot submit the form natively", () => {
    const html = renderToString(<SubmitButton>Sign in</SubmitButton>);
    const button = new DOMParser().parseFromString(html, "text/html").querySelector("button");
    expect(button?.type).toBe("submit");
    expect(button?.disabled).toBe(true);
  });

  it("is enabled once rendered on the client", () => {
    render(<SubmitButton>Sign in</SubmitButton>);
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("still honours its own disabled reason after hydration", () => {
    render(<SubmitButton disabled>Sign in</SubmitButton>);
    expect(screen.getByRole("button", { name: "Sign in" })).toBeDisabled();
  });
});

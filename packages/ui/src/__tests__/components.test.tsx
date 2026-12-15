import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";

import { Banner, Button, Checkbox, ErrorState, Field, Input, Skeleton, StatusLabel } from "../components";

async function expectNoSeriousAxe(container: HTMLElement) {
  // Colour contrast needs real layout and CSS; it is checked in Playwright and scripts/contrast.py.
  const result = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
  const serious = result.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.help}`)).toEqual([]);
}

describe("Button", () => {
  it("is disabled and announces busy while loading", () => {
    const onClick = vi.fn();
    render(
      <Button loading loadingText="Saving…" onClick={onClick}>
        Save
      </Button>,
    );
    const btn = screen.getByRole("button", { name: "Saving…" });
    expect(btn).toBeDisabled();
    expect(btn).toHaveAttribute("aria-busy", "true");
  });

  it("fires on click when enabled", async () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Save</Button>);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(onClick).toHaveBeenCalledOnce();
  });
});

describe("Field", () => {
  it("labels the control and links hint and error through aria-describedby", () => {
    render(
      <Field label="Email" hint="We send a link." error="Enter a valid email">
        {({ id, describedBy, invalid }) => <Input id={id} aria-describedby={describedBy} aria-invalid={invalid} />}
      </Field>,
    );
    const input = screen.getByLabelText("Email");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription("We send a link. Enter a valid email");
  });

  it("keeps a polite live region mounted before any error so it is announced", () => {
    const { container, rerender } = render(
      <Field label="Name">{({ id, describedBy }) => <Input id={id} aria-describedby={describedBy} />}</Field>,
    );
    const live = container.querySelector('[aria-live="polite"]');
    expect(live).toBeInTheDocument();
    rerender(
      <Field label="Name" error="Required">
        {({ id, describedBy }) => <Input id={id} aria-describedby={describedBy} />}
      </Field>,
    );
    expect(container.querySelector('[aria-live="polite"]')).toHaveTextContent("Required");
  });
});

describe("state is never colour-only", () => {
  it("banners carry a role and visible title text", () => {
    render(<Banner tone="error" title="Could not save" />);
    expect(screen.getByRole("alert")).toHaveTextContent("Could not save");
  });

  it("status labels carry text, with the glyph hidden from assistive tech", () => {
    const { container } = render(<StatusLabel status="blocked">Suspended</StatusLabel>);
    expect(container).toHaveTextContent("Suspended");
    expect(container.querySelector('[aria-hidden="true"]')).toHaveTextContent("✕");
  });

  it("error state shows the request id for support and a retry button", async () => {
    const retry = vi.fn();
    render(<ErrorState message="Server error" requestId="req-123" onRetry={retry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("req-123");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it("skeletons announce loading", () => {
    render(<Skeleton label="Loading users" />);
    expect(screen.getByRole("status", { name: "Loading users" })).toBeInTheDocument();
  });
});

describe("axe", () => {
  it("a composed form has no serious violations", async () => {
    const { container } = render(
      <main>
        <form aria-label="Example">
          <Field label="Email" error="Required">
            {({ id, describedBy, invalid }) => <Input id={id} aria-describedby={describedBy} aria-invalid={invalid} />}
          </Field>
          <Checkbox label="I agree" description="You can withdraw at any time." />
          <Banner tone="warning" title="Offline" />
          <Button type="submit">Send</Button>
        </form>
      </main>,
    );
    await expectNoSeriousAxe(container);
  });
});

describe("Checkbox error", () => {
  it("ties the error to the box and marks it invalid", () => {
    render(<Checkbox label="I accept" description="Read the notice" error="Accept to continue." />);
    const box = screen.getByRole("checkbox", { name: "I accept" });
    expect(box).toHaveAttribute("aria-invalid", "true");
    expect(box).toHaveAccessibleDescription(/^Read the notice\s+Accept to continue\.$/);
    expect(screen.getByRole("alert")).toHaveTextContent("Accept to continue.");
  });

  it("is neither invalid nor described by an error when there is none", () => {
    render(<Checkbox label="I accept" />);
    const box = screen.getByRole("checkbox", { name: "I accept" });
    expect(box).not.toHaveAttribute("aria-invalid");
    expect(box).not.toHaveAttribute("aria-describedby");
  });
});

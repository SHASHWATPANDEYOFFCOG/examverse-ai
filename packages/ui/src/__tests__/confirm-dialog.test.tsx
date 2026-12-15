import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { useState } from "react";

import { ConfirmDialog } from "../confirm-dialog";

// jsdom has no modal dialog; the real behaviour (inert page, Escape, focus return) is covered in Playwright.
beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
});

function Harness(props: { onConfirm: () => void; blocked?: string | null; pending?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Suspend
      </button>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title="Suspend Asha Verma?"
        description="Their sessions end now and they cannot sign in until an admin restores the account."
        confirmLabel="Suspend account"
        cancelLabel="Cancel"
        onConfirm={props.onConfirm}
        confirmBlockedReason={props.blocked}
        pending={props.pending}
      />
    </>
  );
}

describe("ConfirmDialog", () => {
  it("names the subject and the consequence, and confirms only on the explicit button", async () => {
    const onConfirm = vi.fn();
    render(<Harness onConfirm={onConfirm} />);
    await userEvent.click(screen.getByRole("button", { name: "Suspend" }));
    const dialog = screen.getByRole("alertdialog", { name: "Suspend Asha Verma?" });
    expect(dialog).toHaveAccessibleDescription(/sessions end now/);
    expect(onConfirm).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Suspend account" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it("cancel closes without confirming", async () => {
    const onConfirm = vi.fn();
    render(<Harness onConfirm={onConfirm} />);
    await userEvent.click(screen.getByRole("button", { name: "Suspend" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  // The browser returns focus to the opener only when the element itself is closed (checked for real in Playwright).
  it("closes the element itself on cancel and before a caller unmounts it", async () => {
    const close = vi.spyOn(HTMLDialogElement.prototype, "close");
    function Unmounting() {
      const [open, setOpen] = useState(true);
      return open ? (
        <ConfirmDialog
          open
          onOpenChange={setOpen}
          title="Withdraw?"
          description="It takes effect now."
          confirmLabel="Withdraw"
          cancelLabel="Keep it"
          onConfirm={() => setOpen(false)}
        />
      ) : null;
    }
    const first = render(<Unmounting />);
    await userEvent.click(screen.getByRole("button", { name: "Keep it" }));
    expect(close).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alertdialog")).toBeNull();
    first.unmount();

    close.mockClear();
    render(<Unmounting />);
    const dialog = screen.getByRole("alertdialog");
    await userEvent.click(screen.getByRole("button", { name: "Withdraw" }));
    expect(close).toHaveBeenCalledTimes(1);
    expect(dialog.isConnected).toBe(false);
    close.mockRestore();
  });

  it("states why confirm is unavailable", async () => {
    const onConfirm = vi.fn();
    render(<Harness onConfirm={onConfirm} blocked="Enter your password to continue." />);
    await userEvent.click(screen.getByRole("button", { name: "Suspend" }));
    const confirm = screen.getByRole("button", { name: "Suspend account" });
    expect(confirm).toBeDisabled();
    expect(confirm).toHaveAccessibleDescription("Enter your password to continue.");
  });

  it("has no serious axe violations when open", async () => {
    const { container } = render(<Harness onConfirm={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Suspend" }));
    const result = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
    expect(result.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
  });
});

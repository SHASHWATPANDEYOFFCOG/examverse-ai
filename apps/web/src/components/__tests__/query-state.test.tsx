import { onlineManager, QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { LocaleProvider } from "@/lib/i18n-client";

import { QueryState } from "../query-state";

function Probe({ fn, empty = false }: { fn: () => Promise<string[]>; empty?: boolean }) {
  const q = useQuery({ queryKey: ["probe"], queryFn: fn, retry: false });
  return (
    <>
      <QueryState
        q={q}
        empty={empty && q.isSuccess && q.data.length === 0}
        emptyTitle="Nothing here yet"
        emptyBody="Add something to see it here."
        errorFallback="Could not load the list."
      />
      {q.data?.length ? <p>{q.data.join(", ")}</p> : null}
    </>
  );
}

function renderProbe(fn: () => Promise<string[]>, { empty = false, locale = "en" as "en" | "hi" } = {}) {
  // Same network mode as the app's client (components/providers.tsx).
  const client = new QueryClient({ defaultOptions: { queries: { networkMode: "online" } } });
  return render(
    <LocaleProvider locale={locale}>
      <QueryClientProvider client={client}>
        <Probe fn={fn} empty={empty} />
      </QueryClientProvider>
    </LocaleProvider>,
  );
}

afterEach(() => onlineManager.setOnline(true));

describe("QueryState", () => {
  it("says the device is offline instead of loading forever when a query cannot start", async () => {
    onlineManager.setOnline(false);
    const fn = vi.fn(() => Promise.resolve(["a"]));
    renderProbe(fn);
    expect(await screen.findByRole("status")).toHaveTextContent("You are offline");
    expect(fn).not.toHaveBeenCalled();
    // Reconnecting resumes the paused query and shows the data.
    onlineManager.setOnline(true);
    expect(await screen.findByText("a")).toBeInTheDocument();
    expect(screen.queryByText("You are offline")).not.toBeInTheDocument();
  });

  it("translates the offline state", async () => {
    onlineManager.setOnline(false);
    renderProbe(() => Promise.resolve([]), { locale: "hi" });
    expect(await screen.findByRole("status")).toHaveTextContent("आप ऑफ़लाइन हैं");
  });

  it("shows a skeleton while loading online", () => {
    renderProbe(() => new Promise(() => {}));
    expect(screen.queryByText("You are offline")).not.toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();
  });

  it("shows the error with a retry that works", async () => {
    let fail = true;
    renderProbe(() => (fail ? Promise.reject(new Error("boom")) : Promise.resolve(["back"])));
    expect(await screen.findByText("Could not load the list.")).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("back")).toBeInTheDocument();
  });

  it("shows the empty state with what to do next", async () => {
    renderProbe(() => Promise.resolve([]), { empty: true });
    expect(await screen.findByText("Nothing here yet")).toBeInTheDocument();
    expect(screen.getByText("Add something to see it here.")).toBeInTheDocument();
  });
});

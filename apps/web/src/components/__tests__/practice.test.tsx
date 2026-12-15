import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";

import { buildResponse, describeKey, Practice } from "@/components/question/practice";
import type { InnerSpec } from "@/lib/question-spec";

vi.mock("next/navigation", () => ({ usePathname: () => "/questions/q1", useRouter: () => ({ replace: vi.fn() }) }));

const L2 = ["A", "B"];

describe("buildResponse builds the API shape for every answerable type, and nothing while incomplete", () => {
  const cases: [InnerSpec, Record<string, unknown>, Record<string, unknown>][] = [
    [{ type: "MCQ", option_labels: L2 }, { option: "B" }, { type: "MCQ", option: "B" }],
    [{ type: "ASSERTION_REASON", option_labels: L2 }, { option: "A" }, { type: "ASSERTION_REASON", option: "A" }],
    [{ type: "MSQ", option_labels: L2 }, { options: ["A", "B"] }, { type: "MSQ", options: ["A", "B"] }],
    [{ type: "NAT", value_kind: "DECIMAL" }, { value: "2.5" }, { type: "NAT", value: "2.5" }],
    [{ type: "TRUE_FALSE" }, { value: false }, { type: "TRUE_FALSE", value: false }],
    [
      {
        type: "FILL_BLANK",
        blanks: [
          { id: "a", kind: "TEXT" },
          { id: "b", kind: "NUMBER" },
        ],
      },
      { blanks: { a: " Delhi ", b: "" } },
      { type: "FILL_BLANK", blanks: { a: "Delhi", b: "" } },
    ],
    [
      { type: "MATCH", left_labels: ["P", "Q"], right_labels: ["1", "2"], one_to_one: true },
      { pairs: { P: ["2"], Q: [] } },
      { type: "MATCH", pairs: { P: ["2"] } },
    ],
    [
      { type: "MATRIX_MATCH", row_labels: ["P"], col_labels: ["1", "2"] },
      { cells: { P: ["1", "2"] } },
      { type: "MATRIX_MATCH", cells: { P: ["1", "2"] } },
    ],
    [{ type: "DESCRIPTIVE" }, { text: "Because" }, { type: "DESCRIPTIVE", text: "Because" }],
    [
      { type: "CODING", mode: "CHOICE", language_options: [], option_labels: L2 },
      { option: "A" },
      { type: "CODING", option: "A" },
    ],
    [{ type: "CODING", mode: "OUTPUT", language_options: [] }, { output: "42" }, { type: "CODING", output: "42" }],
  ];
  it.each(cases)("%o", (spec, answer, expected) => {
    expect(buildResponse(spec, answer)).toEqual(expected);
    expect(buildResponse(spec, {})).toBeNull();
  });
});

describe("describeKey puts the revealed key in words", () => {
  it.each([
    [{ type: "MCQ", correct: ["B"] }, "Option B"],
    [{ type: "MSQ", correct: ["A", "C"] }, "Option A, C"],
    [
      {
        type: "NAT",
        accepted: [
          { kind: "RANGE", min: "1.2", max: "1.3" },
          { kind: "ABS_TOL", value: "5", tol: "0.1" },
        ],
      },
      "Accepted: from 1.2 to 1.3 or 5 ± 0.1",
    ],
    [{ type: "MATCH", pairs: { P: ["1"], Q: ["2", "3"] } }, "P → 1; Q → 2, 3"],
    [
      { type: "FILL_BLANK", blanks: { a: { kind: "TEXT", accepted: ["Delhi", "New Delhi"] } } },
      "Blank 1: Delhi or New Delhi",
    ],
    [{ type: "TRUE_FALSE", value: true }, "True"],
    [{ type: "PASSAGE_SET_ITEM", inner: { type: "MCQ", correct: ["A"] } }, "Option A"],
    [{ type: "UNKNOWN" }, "The key cannot be displayed in this version of the app."],
  ])("%o", (key, text) => {
    render(<p>{describeKey(key)}</p>);
    expect(screen.getByText(text)).toBeInTheDocument();
  });
});

function wrap(children: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

// The session hook and the API client are mocked at the module boundary; the component logic is real.
const session = vi.hoisted(() => ({ me: null as Record<string, unknown> | null }));
const post = vi.hoisted(() => vi.fn());
vi.mock("@/lib/session", () => ({ useMe: () => ({ data: session.me, isPending: false }) }));
vi.mock("@/lib/api", async () => {
  const client = await import("@examverse/api-client");
  return {
    api: { POST: post },
    call: async (fn: () => Promise<{ data?: unknown; error?: unknown; response: Response }>) =>
      client.unwrap(await fn()),
    errorMessage: (err: unknown, fallback: string) =>
      err instanceof client.ApiError ? (err.problem.detail ?? fallback) : fallback,
  };
});

const reply = (status: number, body: unknown) => ({
  data: status < 400 ? body : undefined,
  error: status >= 400 ? body : undefined,
  response: new Response(null, { status }),
});

describe("Practice", () => {
  afterEach(() => {
    post.mockReset();
    session.me = null;
  });

  it("asks a signed-out visitor to sign in, and shows no answer inputs or key", () => {
    render(wrap(<Practice questionId="q1" spec={{ type: "MCQ", option_labels: L2 }} />));
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login?next=%2Fquestions%2Fq1");
    expect(screen.queryByRole("radio")).toBeNull();
  });

  it("checks an answer and reveals the key only after answering", async () => {
    session.me = { id: "u", roles: ["STUDENT"] };
    post.mockResolvedValue(
      reply(200, {
        data: {
          result: "WRONG",
          correct: false,
          marks_preview: "-1",
          key: { type: "MCQ", correct: ["B"] },
          key_kind: "OFFICIAL_FINAL",
        },
        meta: {},
      }),
    );
    const user = userEvent.setup();
    render(
      wrap(<Practice questionId="q1" spec={{ type: "PASSAGE_SET_ITEM", inner: { type: "MCQ", option_labels: L2 } }} />),
    );
    const button = screen.getByRole("button", { name: "Check answer" });
    expect(button).toBeDisabled();
    expect(screen.queryByText(/Official final key/)).toBeNull();
    await user.click(screen.getByRole("radio", { name: "Option A" }));
    await user.click(button);
    expect(await screen.findByText(/Not correct · -1 marks under the official scheme/)).toBeInTheDocument();
    expect(screen.getByText(/Official final key/).parentElement).toHaveTextContent("Official final key: Option B");
    expect(screen.getByRole("radio", { name: "Option A" })).toBeDisabled();
    expect(post).toHaveBeenCalledWith("/api/v1/questions/{question_id}/check", {
      params: { path: { question_id: "q1" } },
      body: { response: { type: "PASSAGE_SET_ITEM", inner: { type: "MCQ", option: "A" } } },
    });
  });

  it("explains when a question has no published key", async () => {
    session.me = { id: "u", roles: ["STUDENT"] };
    post.mockResolvedValue(
      reply(409, {
        type: "/problems/no_answer_key",
        title: "Conflict",
        status: 409,
        code: "no_answer_key",
        detail: "This question has no published answer key yet.",
      }),
    );
    const user = userEvent.setup();
    render(wrap(<Practice questionId="q1" spec={{ type: "TRUE_FALSE" }} />));
    await user.click(screen.getByRole("radio", { name: "True" }));
    await user.click(screen.getByRole("button", { name: "Check answer" }));
    expect(await screen.findByText("This question has no published answer key yet.")).toBeInTheDocument();
  });
});

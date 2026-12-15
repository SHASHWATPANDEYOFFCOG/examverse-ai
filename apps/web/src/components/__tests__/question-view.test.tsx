import { render, screen, within } from "@testing-library/react";

import { type PublicQuestion, QuestionView } from "@/components/question/question-view";

/* Test fixtures written for these tests: they are not real exam questions. */
function question(overrides: Partial<PublicQuestion>): PublicQuestion {
  return {
    id: "00000000-0000-7000-8000-000000000001",
    exam_slug: "test-exam",
    paper: {
      id: "00000000-0000-7000-8000-000000000002",
      year: 2024,
      paper_code: "P1",
      shift: null,
      session: null,
      set_label: null,
    },
    question_number: "7",
    question_type: "MCQ",
    origin: "OFFICIAL_PYQ",
    verification_status: "VERIFIED",
    difficulty: null,
    marks: "4.00",
    negative_marks: "1.00",
    presentation_tags: [],
    is_demo: false,
    published_at: "2026-12-01T00:00:00Z",
    version_no: 1,
    original_language: "en",
    stem_markdown: "Test stem",
    answer_spec: { type: "MCQ", option_labels: ["A", "B"] },
    options: [
      { label: "A", side: null, body_markdown: "First" },
      { label: "B", side: null, body_markdown: "Second" },
    ],
    translations: [],
    passage: null,
    assets: [],
    topics: [],
    sources: [],
    ...overrides,
  };
}

const opts = (labels: string[], side: string | null = null) =>
  labels.map((label) => ({ label, side, body_markdown: `Option ${label}` }));

const CASES: [string, Partial<PublicQuestion>, RegExp, number][] = [
  ["MCQ", {}, /choose one option/i, 2],
  [
    "ASSERTION_REASON",
    { question_type: "ASSERTION_REASON", answer_spec: { type: "ASSERTION_REASON", option_labels: ["A", "B"] } },
    /choose one option/i,
    2,
  ],
  [
    "MSQ",
    { question_type: "MSQ", answer_spec: { type: "MSQ", option_labels: ["A", "B"], max_select: 2 } },
    /one or more options.*at most 2/i,
    2,
  ],
  [
    "NAT",
    {
      question_type: "NAT",
      answer_spec: { type: "NAT", value_kind: "DECIMAL", decimals: 2, unit: "m/s" },
      options: [],
    },
    /rounded to 2 decimal places in m\/s/i,
    0,
  ],
  [
    "MATCH",
    {
      question_type: "MATCH",
      answer_spec: { type: "MATCH", left_labels: ["P", "Q"], right_labels: ["1", "2"], one_to_one: true },
      options: [...opts(["P", "Q"], "LEFT"), ...opts(["1", "2"], "RIGHT")],
    },
    /list i with one item in list ii/i,
    4,
  ],
  [
    "MATRIX_MATCH",
    {
      question_type: "MATRIX_MATCH",
      answer_spec: { type: "MATRIX_MATCH", row_labels: ["P", "Q"], col_labels: ["1", "2"] },
      options: [...opts(["P", "Q"], "LEFT"), ...opts(["1", "2"], "RIGHT")],
    },
    /every column that applies/i,
    4,
  ],
  [
    "FILL_BLANK",
    {
      question_type: "FILL_BLANK",
      answer_spec: {
        type: "FILL_BLANK",
        blanks: [
          { id: "a", kind: "TEXT" },
          { id: "b", kind: "NUMBER" },
        ],
      },
      options: [],
    },
    /fill 2 blanks \(some take a number\)/i,
    0,
  ],
  [
    "TRUE_FALSE",
    { question_type: "TRUE_FALSE", answer_spec: { type: "TRUE_FALSE" }, options: [] },
    /answer true or false/i,
    0,
  ],
  [
    "DESCRIPTIVE",
    { question_type: "DESCRIPTIVE", answer_spec: { type: "DESCRIPTIVE", word_limit: 150 }, options: [] },
    /up to 150 words. not marked automatically/i,
    0,
  ],
  [
    "CODING choice",
    {
      question_type: "CODING",
      answer_spec: {
        type: "CODING",
        mode: "CHOICE",
        language_options: ["python"],
        starter_code: "print(1)",
        option_labels: ["A", "B"],
      },
    },
    /code is never run/i,
    2,
  ],
  [
    "CODING output",
    { question_type: "CODING", answer_spec: { type: "CODING", mode: "OUTPUT", language_options: [] }, options: [] },
    /exact output/i,
    0,
  ],
  [
    "PASSAGE_SET_ITEM",
    {
      question_type: "PASSAGE_SET_ITEM",
      answer_spec: { type: "PASSAGE_SET_ITEM", inner: { type: "MCQ", option_labels: ["A", "B"] } },
      passage: {
        id: "00000000-0000-7000-8000-000000000003",
        title: "Passage title",
        body_markdown: "Passage body",
        assets: [],
      },
    },
    /choose one option/i,
    2,
  ],
  [
    "CASE_STUDY_ITEM",
    {
      question_type: "CASE_STUDY_ITEM",
      answer_spec: { type: "CASE_STUDY_ITEM", inner: { type: "NAT", value_kind: "INTEGER" } },
      options: [],
    },
    /whole number/i,
    0,
  ],
];

describe("QuestionView renders every question type", () => {
  it.each(CASES)("%s", (_name, overrides, hint, optionCount) => {
    const { container } = render(<QuestionView question={question(overrides)} />);
    expect(screen.getByText(hint)).toBeInTheDocument();
    expect(container.querySelectorAll("ol li")).toHaveLength(optionCount);
    expect(container).not.toHaveTextContent(/correct answer is|answer key/i);
  });

  it("shows the passage for passage items", () => {
    render(<QuestionView question={question(CASES[11]![1])} />);
    const passage = screen.getByRole("region", { name: "Passage" });
    expect(within(passage).getByText("Passage body")).toBeInTheDocument();
  });

  it("shows starter code for coding questions", () => {
    const { container } = render(<QuestionView question={question(CASES[9]![1])} />);
    expect(container.querySelector("pre code")).toHaveTextContent("print(1)");
  });
});

describe("QuestionView labels and states", () => {
  it("always shows the origin, and the demo label on demo data", () => {
    render(<QuestionView question={question({ origin: "AI_GENERATED", is_demo: true })} />);
    expect(screen.getByText("AI-generated, reviewed by a person")).toBeInTheDocument();
    expect(screen.queryByText(/official/i)).toBeNull();
    expect(screen.getByText("Demo data")).toBeInTheDocument();
  });

  it("shows paper, number and marking", () => {
    render(<QuestionView question={question({})} />);
    expect(screen.getByText("Official previous-year question")).toBeInTheDocument();
    expect(screen.getByText(/2024 · P1 · Q7/)).toBeInTheDocument();
    expect(screen.getByText(/4.00 marks, −1.00 if wrong/)).toBeInTheDocument();
  });

  it("uses the Hindi translation with lang=hi, falling back to the original option text", () => {
    const q = question({
      translations: [
        {
          language: "hi",
          stem_markdown: "हिंदी प्रश्न",
          options_markdown: { A: "पहला" },
          is_original: false,
          translation_origin: "OFFICIAL",
        },
      ],
    });
    const { container } = render(<QuestionView question={q} language="hi" />);
    expect(container.querySelector("[lang='hi']")).toHaveTextContent("हिंदी प्रश्न");
    expect(screen.getByText("पहला")).toBeInTheDocument();
    expect(screen.getByText("Second")).toBeInTheDocument();
  });

  it("renders sanitised tables in a labelled scroll region", () => {
    const q = question({
      assets: [
        {
          id: "00000000-0000-7000-8000-000000000004",
          kind: "TABLE_HTML",
          alt_text_en: "Table of values",
          alt_text_hi: null,
          table_html: "<table><tbody><tr><td>1</td></tr></tbody></table>",
          width_px: null,
          height_px: null,
        },
      ],
    });
    render(<QuestionView question={q} />);
    const region = screen.getByRole("region", { name: "Table of values" });
    expect(region).toHaveAttribute("tabindex", "0");
    expect(within(region).getByRole("cell")).toHaveTextContent("1");
  });

  it("shows attribution and licence links", () => {
    const q = question({
      sources: [
        {
          kind: "OPEN_LICENSED",
          name: "Test source",
          attribution_text: null,
          licence_name: "CC BY 4.0",
          licence_url: "https://creativecommons.org/licenses/by/4.0/",
        },
      ],
    });
    render(<QuestionView question={q} />);
    expect(screen.getByText(/Openly licensed: Test source/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "CC BY 4.0" })).toHaveAttribute("rel", "license noopener noreferrer");
  });

  it("says so when the answer format is unknown instead of guessing", () => {
    render(<QuestionView question={question({ answer_spec: { type: "HOLOGRAM" } })} />);
    expect(screen.getByRole("note")).toHaveTextContent(/cannot be displayed/);
  });
});

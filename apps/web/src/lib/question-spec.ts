import { z } from "zod";

/*
 * The answer spec a question carries (ADR-039): what to render (option labels, columns, blanks, unit), never the key.
 * Mirrors apps/api/src/examverse_api/questions/types.py. Parsed at runtime so a malformed or newer spec shows an
 * honest "cannot be displayed" state instead of a broken question.
 */
const label = z.string().regex(/^[A-Za-z0-9]{1,10}$/);
const labels = z.array(label).min(2).max(10);

const mcq = z.object({ type: z.literal("MCQ"), option_labels: labels });
const assertionReason = z.object({ type: z.literal("ASSERTION_REASON"), option_labels: labels });
const msq = z.object({
  type: z.literal("MSQ"),
  option_labels: labels,
  min_select: z.number().int().min(1).nullish(),
  max_select: z.number().int().min(1).nullish(),
});
const nat = z.object({
  type: z.literal("NAT"),
  value_kind: z.enum(["INTEGER", "DECIMAL"]),
  unit: z.string().max(20).nullish(),
  decimals: z.number().int().min(0).max(6).nullish(),
});
const match = z.object({
  type: z.literal("MATCH"),
  left_labels: labels,
  right_labels: labels,
  one_to_one: z.boolean(),
});
const matrixMatch = z.object({ type: z.literal("MATRIX_MATCH"), row_labels: labels, col_labels: labels });
const fillBlank = z.object({
  type: z.literal("FILL_BLANK"),
  blanks: z
    .array(z.object({ id: z.string().regex(/^[a-z0-9_]{1,20}$/), kind: z.enum(["TEXT", "NUMBER"]) }))
    .min(1)
    .max(20),
});
const trueFalse = z.object({ type: z.literal("TRUE_FALSE") });
const descriptive = z.object({ type: z.literal("DESCRIPTIVE"), word_limit: z.number().int().min(1).nullish() });
const coding = z.object({
  type: z.literal("CODING"),
  mode: z.enum(["CHOICE", "OUTPUT"]),
  language_options: z.array(z.string()).default([]),
  starter_code: z.string().max(20000).nullish(),
  option_labels: z.array(label).nullish(),
});

export const innerSpec = z.discriminatedUnion("type", [
  mcq,
  assertionReason,
  msq,
  nat,
  match,
  matrixMatch,
  fillBlank,
  trueFalse,
  descriptive,
  coding,
]);
export const answerSpec = z.discriminatedUnion("type", [
  ...innerSpec.options,
  z.object({ type: z.literal("PASSAGE_SET_ITEM"), inner: innerSpec }),
  z.object({ type: z.literal("CASE_STUDY_ITEM"), inner: innerSpec }),
]);

export type InnerSpec = z.infer<typeof innerSpec>;
export type AnswerSpec = z.infer<typeof answerSpec>;

export function parseSpec(value: unknown): AnswerSpec | null {
  const parsed = answerSpec.safeParse(value);
  return parsed.success ? parsed.data : null;
}

/** The spec that decides the answer widget: the inner one for passage and case-study items. */
export function innerOf(spec: AnswerSpec): InnerSpec {
  return spec.type === "PASSAGE_SET_ITEM" || spec.type === "CASE_STUDY_ITEM" ? spec.inner : spec;
}

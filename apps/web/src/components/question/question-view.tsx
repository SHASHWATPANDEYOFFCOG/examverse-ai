import type { components } from "@examverse/api-client";
import { DemoDataLabel } from "@examverse/ui";
import type { ReactNode } from "react";

import { RichText } from "@/components/question/rich-text";
import { TableRegion } from "@/components/table-region";
import { originLabel, questionTypeLabel, sourceKindLabel } from "@/lib/labels";
import { type InnerSpec, innerOf, parseSpec } from "@/lib/question-spec";

/*
 * Read view of one published question (server component): origin and demo labels, passage, stem, tables, the
 * answer format for its type, and source attribution. It never receives or shows an answer key. Interactive
 * answering wraps this view (practice, M2 step 6; mocks, M5).
 */
export type PublicQuestion = components["schemas"]["PublicQuestion"];
type Asset = components["schemas"]["PublicAsset"];
type Option = components["schemas"]["PublicOption"];
export type Language = "en" | "hi";

export function OriginLabel({ origin }: { origin: string }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-sm border border-border-strong px-2 py-0.5 text-sm font-medium text-text">
      <span aria-hidden="true">{origin === "OFFICIAL_PYQ" ? "■" : origin === "AI_GENERATED" ? "◇" : "□"}</span>
      {originLabel(origin)}
    </span>
  );
}

function Assets({ assets, language }: { assets: Asset[]; language: Language }) {
  if (assets.length === 0) return null;
  return (
    <div className="flex flex-col gap-3">
      {assets.map((a) => {
        const alt = (language === "hi" && a.alt_text_hi) || a.alt_text_en;
        if (a.kind === "TABLE_HTML" && a.table_html)
          return (
            <TableRegion key={a.id} label={alt}>
              {/* Allow-list sanitised by the API on write and again on read (questions/sanitise.py). */}
              <div className="question-table" dangerouslySetInnerHTML={{ __html: a.table_html }} />
            </TableRegion>
          );
        // Image files are served once the upload pipeline exists (M3); until then the description stands in.
        return (
          <figure key={a.id} className="rounded-sm border border-border p-3 text-muted">
            <figcaption>Figure: {alt}</figcaption>
          </figure>
        );
      })}
    </div>
  );
}

interface Texts {
  stem: string;
  option: (o: Option) => string;
  lang: Language;
}

function textsFor(q: PublicQuestion, language: Language): Texts {
  const t = q.translations.find((x) => x.language === language);
  if (!t || language === q.original_language)
    return { stem: q.stem_markdown, option: (o) => o.body_markdown, lang: q.original_language as Language };
  const options = t.options_markdown as Record<string, string>;
  return {
    stem: t.stem_markdown,
    option: (o) => (typeof options[o.label] === "string" ? options[o.label]! : o.body_markdown),
    lang: language,
  };
}

function OptionList({ options, texts, label }: { options: Option[]; texts: Texts; label: string }) {
  return (
    <ol aria-label={label} className="flex flex-col gap-2">
      {options.map((o) => (
        <li key={`${o.side ?? ""}${o.label}`} className="flex gap-3 rounded-sm border border-border p-3">
          <span className="font-semibold" aria-hidden="true">
            ({o.label})
          </span>
          <span className="sr-only">Option {o.label}:</span>
          <RichText source={texts.option(o)} lang={texts.lang} className="flex flex-col gap-1" />
        </li>
      ))}
    </ol>
  );
}

function Hint({ children }: { children: ReactNode }) {
  return <p className="text-sm text-muted">{children}</p>;
}

function AnswerFormat({ spec, options, texts }: { spec: InnerSpec; options: Option[]; texts: Texts }) {
  switch (spec.type) {
    case "MCQ":
    case "ASSERTION_REASON":
      return (
        <>
          <Hint>Choose one option.</Hint>
          <OptionList options={options} texts={texts} label="Options" />
        </>
      );
    case "MSQ": {
      const limits = [
        spec.min_select ? `at least ${spec.min_select}` : null,
        spec.max_select ? `at most ${spec.max_select}` : null,
      ].filter(Boolean);
      return (
        <>
          <Hint>One or more options may be correct{limits.length ? ` (choose ${limits.join(" and ")})` : ""}.</Hint>
          <OptionList options={options} texts={texts} label="Options" />
        </>
      );
    }
    case "NAT":
      return (
        <Hint>
          Enter a {spec.value_kind === "INTEGER" ? "whole number" : "number"}
          {spec.decimals != null && spec.value_kind === "DECIMAL" ? `, rounded to ${spec.decimals} decimal places` : ""}
          {spec.unit ? ` in ${spec.unit}` : ""}.
        </Hint>
      );
    case "MATCH":
    case "MATRIX_MATCH": {
      const left = options.filter((o) => o.side === "LEFT");
      const right = options.filter((o) => o.side === "RIGHT");
      return (
        <>
          <Hint>
            {spec.type === "MATCH"
              ? `Match each item in List I with ${spec.one_to_one ? "one item" : "one or more items"} in List II.`
              : "Match each row with every column that applies."}
          </Hint>
          <div className="grid gap-3 md:grid-cols-2">
            <OptionList options={left} texts={texts} label="List I" />
            <OptionList options={right} texts={texts} label="List II" />
          </div>
        </>
      );
    }
    case "FILL_BLANK":
      return (
        <Hint>
          Fill {spec.blanks.length === 1 ? "the blank" : `${spec.blanks.length} blanks`}
          {spec.blanks.some((b) => b.kind === "NUMBER") ? " (some take a number)" : ""}.
        </Hint>
      );
    case "TRUE_FALSE":
      return <Hint>Answer true or false.</Hint>;
    case "DESCRIPTIVE":
      return (
        <Hint>
          Written answer{spec.word_limit ? `, up to ${spec.word_limit} words` : ""}. Not marked automatically.
        </Hint>
      );
    case "CODING":
      return (
        <>
          {spec.starter_code ? (
            <RichText source={"```" + (spec.language_options[0] ?? "") + "\n" + spec.starter_code + "\n```"} />
          ) : null}
          {spec.mode === "CHOICE" ? (
            <>
              <Hint>Choose one option. Code is never run.</Hint>
              <OptionList options={options} texts={texts} label="Options" />
            </>
          ) : (
            <Hint>Type the exact output of the program. Code is never run.</Hint>
          )}
        </>
      );
  }
}

export function QuestionView({ question, language = "en" }: { question: PublicQuestion; language?: Language }) {
  const spec = parseSpec(question.answer_spec);
  const texts = textsFor(question, language);
  const paper = question.paper;
  return (
    <article className="flex flex-col gap-4 rounded-sm border border-border bg-content p-4 md:p-6">
      <header className="flex flex-wrap items-center gap-2 text-sm text-muted">
        <OriginLabel origin={question.origin} />
        {question.is_demo ? <DemoDataLabel /> : null}
        <span>{questionTypeLabel(question.question_type)}</span>
        {paper ? (
          <span>
            {paper.year} · {paper.paper_code}
            {paper.shift ? ` · ${paper.shift}` : ""}
            {question.question_number ? ` · Q${question.question_number}` : ""}
          </span>
        ) : null}
        {question.marks != null ? (
          <span>
            {question.marks} marks{question.negative_marks ? `, −${question.negative_marks} if wrong` : ""}
          </span>
        ) : null}
      </header>

      {question.passage ? (
        <section aria-label="Passage" className="flex flex-col gap-3 border-l-4 border-border-strong pl-4">
          {question.passage.title ? <h3 className="font-semibold">{question.passage.title}</h3> : null}
          <RichText source={question.passage.body_markdown} lang={question.original_language} />
          <Assets assets={question.passage.assets} language={language} />
        </section>
      ) : null}

      <RichText source={texts.stem} lang={texts.lang} className="flex flex-col gap-3 text-lg leading-8" />
      <Assets assets={question.assets} language={language} />

      {spec ? (
        <AnswerFormat spec={innerOf(spec)} options={question.options} texts={texts} />
      ) : (
        <p role="note" className="rounded-sm border border-border p-3">
          This question&apos;s answer format cannot be displayed in this version of the app.
        </p>
      )}

      {question.sources.length > 0 ? (
        <footer className="border-t border-border pt-3 text-sm text-muted">
          <h3 className="sr-only">Source</h3>
          <ul className="flex flex-col gap-1">
            {question.sources.map((s) => (
              <li key={s.name}>
                {s.attribution_text ?? `${sourceKindLabel(s.kind)}: ${s.name}`}
                {s.licence_name ? (
                  <>
                    {" · "}
                    {s.licence_url ? (
                      <a className="underline" href={s.licence_url} rel="license noopener noreferrer">
                        {s.licence_name}
                      </a>
                    ) : (
                      s.licence_name
                    )}
                  </>
                ) : null}
              </li>
            ))}
          </ul>
        </footer>
      ) : null}
    </article>
  );
}

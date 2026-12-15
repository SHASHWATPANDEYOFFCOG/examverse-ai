import katex from "katex";
import { Fragment, type ReactNode } from "react";

/*
 * Question text renderer (spec H; M2 plan step 6). A restricted Markdown subset plus LaTeX math:
 *   paragraphs (single line breaks kept, because statements such as "I. … II. …" depend on them), "- " and "1. "
 *   lists, **bold**, *italic*, `code`, fenced code blocks, $inline$ and $$display$$ math.
 * No raw HTML, links or images: everything except math is a React text node. Math goes through KaTeX with
 * `trust: false` (no \href, \includegraphics, \htmlData…), MathML output (no fonts or CSS to load) and expansion
 * limits; a formula KaTeX refuses is shown as its source, labelled, never silently dropped.
 */

const KATEX_OPTIONS = {
  output: "mathml",
  trust: false,
  strict: "ignore",
  throwOnError: true,
  maxSize: 20,
  maxExpand: 500,
} as const;

export function Formula({ tex, display = false }: { tex: string; display?: boolean }) {
  let html: string;
  try {
    html = katex.renderToString(tex, { ...KATEX_OPTIONS, displayMode: display });
  } catch {
    return (
      <code className="rounded-sm border border-border px-1" title="This formula could not be displayed">
        {display ? `$$${tex}$$` : `$${tex}$`}
      </code>
    );
  }
  const Tag = display ? "div" : "span";
  // KaTeX output with trust:false contains only MathML elements it generated; no input HTML passes through.
  return <Tag className={display ? "my-2 overflow-x-auto" : undefined} dangerouslySetInnerHTML={{ __html: html }} />;
}

// Inline tokens, in priority order. `\$` is a literal dollar sign.
const INLINE = /(\\\$)|\$([^$\n]+?)\$|`([^`\n]+)`|\*\*([^*\n]+)\*\*|(?<![*\w])\*([^*\n]+)\*(?![*\w])/g;

export function inline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let i = 0;
  for (const m of text.matchAll(INLINE)) {
    const start = m.index ?? 0;
    if (start > last) out.push(<Fragment key={i++}>{text.slice(last, start)}</Fragment>);
    if (m[1]) out.push(<Fragment key={i++}>$</Fragment>);
    else if (m[2] !== undefined) out.push(<Formula key={i++} tex={m[2]} />);
    else if (m[3] !== undefined)
      out.push(
        <code key={i++} className="rounded-sm bg-soft px-1 font-mono text-[0.9em]">
          {m[3]}
        </code>,
      );
    else if (m[4] !== undefined) out.push(<strong key={i++}>{inline(m[4])}</strong>);
    else if (m[5] !== undefined) out.push(<em key={i++}>{inline(m[5])}</em>);
    last = start + m[0].length;
  }
  if (last < text.length) out.push(<Fragment key={i++}>{text.slice(last)}</Fragment>);
  return out;
}

function lines(text: string): ReactNode[] {
  return text.split("\n").flatMap((line, j) => (j === 0 ? inline(line) : [<br key={`br${j}`} />, ...inline(line)]));
}

type Block =
  { kind: "code"; text: string; lang: string } | { kind: "math"; text: string } | { kind: "text"; text: string };

/** Split out fenced code and display math first: they may contain blank lines and must not be parsed inside. */
function blocks(source: string): Block[] {
  const out: Block[] = [];
  const re = /```([a-z0-9+#-]*)\n([\s\S]*?)```|\$\$([\s\S]+?)\$\$/g;
  let last = 0;
  for (const m of source.matchAll(re)) {
    const start = m.index ?? 0;
    if (start > last) out.push({ kind: "text", text: source.slice(last, start) });
    if (m[2] !== undefined) out.push({ kind: "code", text: m[2].replace(/\n$/, ""), lang: m[1] ?? "" });
    else out.push({ kind: "math", text: (m[3] ?? "").trim() });
    last = start + m[0].length;
  }
  if (last < source.length) out.push({ kind: "text", text: source.slice(last) });
  return out;
}

function textBlock(text: string, key: string): ReactNode[] {
  return text
    .split(/\n{2,}/)
    .map((b) => b.replace(/^\n+|\s+$/g, ""))
    .filter(Boolean)
    .map((b, j) => {
      const rows = b.split("\n");
      if (rows.every((r) => /^\s*- /.test(r)))
        return (
          <ul key={`${key}-${j}`} className="list-disc pl-6">
            {rows.map((r, k) => (
              <li key={k}>{inline(r.replace(/^\s*- /, ""))}</li>
            ))}
          </ul>
        );
      if (rows.every((r) => /^\s*\d{1,3}\. /.test(r)))
        return (
          <ol key={`${key}-${j}`} className="list-decimal pl-6">
            {rows.map((r, k) => (
              <li key={k}>{inline(r.replace(/^\s*\d{1,3}\. /, ""))}</li>
            ))}
          </ol>
        );
      return <p key={`${key}-${j}`}>{lines(b)}</p>;
    });
}

export function RichText({ source, lang, className }: { source: string; lang?: string; className?: string }) {
  const normalised = source.replace(/\r\n?/g, "\n");
  return (
    <div lang={lang} className={className ?? "flex flex-col gap-3"}>
      {blocks(normalised).flatMap<ReactNode>((b, i) => {
        if (b.kind === "code")
          return [
            <pre key={i} className="overflow-x-auto rounded-sm border border-border bg-soft p-3 font-mono text-sm">
              <code data-language={b.lang || undefined}>{b.text}</code>
            </pre>,
          ];
        if (b.kind === "math") return [<Formula key={i} tex={b.text} display />];
        return textBlock(b.text, String(i));
      })}
    </div>
  );
}

/** One line of option text: inline marks and math only, no blocks. */
export function InlineText({ source, lang }: { source: string; lang?: string }) {
  return <span lang={lang}>{lines(source.replace(/\r\n?/g, "\n").trim())}</span>;
}

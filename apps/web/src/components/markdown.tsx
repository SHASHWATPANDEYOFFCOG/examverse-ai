import { Fragment, type ReactNode } from "react";

/*
 * Minimal, safe Markdown for our own notice texts: headings (#, ##, ###), paragraphs, "- " lists and **bold**.
 * No HTML is interpreted (everything is rendered as React text nodes), so there is no injection surface.
 */
function inline(text: string): ReactNode[] {
  return text
    .split(/(\*\*[^*]+\*\*)/g)
    .map((part, i) =>
      part.startsWith("**") && part.endsWith("**") ? (
        <strong key={i}>{part.slice(2, -2)}</strong>
      ) : (
        <Fragment key={i}>{part}</Fragment>
      ),
    );
}

export function Markdown({ source }: { source: string }) {
  const blocks = source.replace(/\r\n/g, "\n").split(/\n{2,}/);
  return (
    <div className="flex flex-col gap-3 leading-7">
      {blocks.map((block, i) => {
        const b = block.trim();
        if (!b) return null;
        if (b.startsWith("### "))
          return (
            <h4 key={i} className="text-lg font-semibold">
              {inline(b.slice(4))}
            </h4>
          );
        if (b.startsWith("## "))
          return (
            <h3 key={i} className="text-xl font-semibold">
              {inline(b.slice(3))}
            </h3>
          );
        if (b.startsWith("# "))
          return (
            <h2 key={i} className="text-2xl font-semibold">
              {inline(b.slice(2))}
            </h2>
          );
        const lines = b.split("\n");
        if (lines.every((l) => l.trimStart().startsWith("- "))) {
          return (
            <ul key={i} className="list-disc pl-6">
              {lines.map((l, j) => (
                <li key={j}>{inline(l.trimStart().slice(2))}</li>
              ))}
            </ul>
          );
        }
        return <p key={i}>{inline(lines.join(" "))}</p>;
      })}
    </div>
  );
}

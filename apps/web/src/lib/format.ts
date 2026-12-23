export function pct(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${(v * 100).toFixed(digits)}%`;
}

export function num(v: string | number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || v === "") return "—";
  const n = typeof v === "number" ? v : Number(v);
  if (Number.isNaN(n)) return String(v);
  return Number.isInteger(n) ? String(n) : n.toFixed(digits).replace(/\.?0+$/, "");
}

export function date(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function clock(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

export function duration(ms: number): string {
  const s = Math.round(ms / 1000);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m}m ${s % 60}s` : `${Math.floor(m / 60)}h ${m % 60}m`;
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export const qtypeLabel: Record<string, string> = {
  MCQ: "Single correct",
  MSQ: "Multiple correct",
  NAT: "Numerical answer",
};

export const originLabel: Record<string, string> = {
  OFFICIAL_PYQ: "Official previous-year",
  LICENSED: "Licensed",
  EXPERT: "Expert written",
  AI_GENERATED: "AI generated",
  PRIVATE_UPLOAD: "Your upload",
};

export function answerText(a: { choice?: string; choices?: string[]; value?: string } | null | undefined): string {
  if (!a) return "Not answered";
  if (a.choice) return a.choice;
  if (a.choices?.length) return [...a.choices].sort().join(", ");
  if (a.value !== undefined && a.value !== "") return a.value;
  return "Not answered";
}

export function specText(s: { type: string; correct?: string | string[]; min?: string; max?: string } | null): string {
  if (!s) return "—";
  if (s.type === "NAT") return s.min === s.max ? num(s.min, 4) : `${num(s.min, 4)} to ${num(s.max, 4)}`;
  return Array.isArray(s.correct) ? [...s.correct].sort().join(", ") : String(s.correct ?? "—");
}

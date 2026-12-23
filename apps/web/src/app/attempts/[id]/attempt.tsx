"use client";

import {
  AlertTriangle,
  Bookmark,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CloudOff,
  Grid3x3,
  Loader2,
  RefreshCw,
  X,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Logo } from "@/components/logo";
import { AnswerInput } from "@/components/question";
import { Badge, Button, cx, DemoBadge, ErrorNotice, Loading, Notice } from "@/components/ui";
import { deviceToken, forgetDevice, rememberDevice } from "@/lib/attempt-store";
import { ApiError } from "@/lib/api";
import { clock, num, qtypeLabel } from "@/lib/format";
import { useRequireAuth } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { Answer, AttemptState, ResponseState, SaveAck } from "@/lib/types";

type Local = Pick<ResponseState, "answer" | "marked" | "visited" | "time_spent_ms">;

interface Pending {
  qid: string;
  body: { answer: Answer | null; marked: boolean; time_spent_ms: number; client_saved_at: string };
  key: string;
}

type Sync = "saved" | "saving" | "offline" | "error";

const empty: Local = { answer: null, marked: false, visited: false, time_spent_ms: 0 };

function attempted(a: Answer | null): boolean {
  return !!a && (!!a.choice || !!a.choices?.length || (a.value !== undefined && a.value !== ""));
}

export function Attempt({ id }: { id: string }) {
  const { ready } = useRequireAuth();
  const { api } = useSession();
  const router = useRouter();

  const [state, setState] = useState<AttemptState | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [local, setLocal] = useState<Record<string, Local>>({});
  const [index, setIndex] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  const [sync, setSync] = useState<Sync>("saved");
  const [pendingCount, setPendingCount] = useState(0);
  const [writeAccess, setWriteAccess] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<unknown>(null);
  const online = useSyncExternalStore(subscribeOnline, () => navigator.onLine, () => true);
  const [skew, setSkew] = useState(0);

  const version = useRef(0);
  const offset = useRef(0); // server clock minus local clock
  const queue = useRef<Pending[]>([]);
  const running = useRef(false);
  const token = useRef<string | null>(null);
  const openedAt = useRef(0);
  const finished = useRef(false);
  const flushWaiters = useRef<(() => void)[]>([]);
  const localRef = useRef<Record<string, Local>>({});
  const submittingRef = useRef(false);

  const commit = useCallback((next: Record<string, Local>) => {
    localRef.current = next;
    setLocal(next);
  }, []);

  const headers = useCallback((): Record<string, string> => (token.current ? { "X-Device-Token": token.current } : {}), []);

  const adopt = useCallback((s: AttemptState) => {
    if (s.device_token) {
      token.current = s.device_token;
      rememberDevice(s.id, s.device_token);
    }
    offset.current = new Date(s.server_now).getTime() - Date.now();
    setSkew(offset.current);
    openedAt.current = Date.now();
    version.current = s.version;
    setWriteAccess(s.write_access);
    setState(s);
    const next: Record<string, Local> = {};
    for (const q of s.questions) next[q.id] = { ...empty };
    for (const r of s.responses) next[r.question_id] = { answer: r.answer, marked: r.marked, visited: r.visited, time_spent_ms: r.time_spent_ms };
    // Answers still waiting in this tab's queue are newer than the server's copy.
    for (const p of queue.current) next[p.qid] = { ...next[p.qid], ...p.body, visited: true };
    const first = s.questions[0];
    if (first && next[first.id]) next[first.id] = { ...next[first.id], visited: true };
    commit(next);
  }, [commit]);

  const load = useCallback(() => {
    token.current = token.current ?? deviceToken(id);
    return api<AttemptState>(`/attempts/${id}`, { headers: headers() }).then(
      (s) => {
        if (s.status !== "IN_PROGRESS") {
          finished.current = true;
          forgetDevice(id);
          router.replace(`/attempts/${id}/result`);
          return;
        }
        adopt(s);
      },
      (e) => setLoadError(e),
    );
  }, [api, id, headers, adopt, router]);

  useEffect(() => {
    if (ready) void load();
  }, [ready, load]);

  // ------------------------------------------------------------ save queue

  const settle = () => {
    if (!queue.current.length) {
      flushWaiters.current.splice(0).forEach((f) => f());
    }
  };

  const pump = useCallback(async () => {
    if (running.current) return;
    running.current = true;
    let delay = 500;
    try {
      while (queue.current.length && !finished.current) {
        const item = queue.current[0];
        setSync("saving");
        try {
          const ack = await api<SaveAck>(`/attempts/${id}/responses/${item.qid}`, {
            method: "PUT",
            body: { ...item.body, base_version: version.current },
            headers: { ...headers(), "Idempotency-Key": item.key },
          });
          version.current = ack.version;
          queue.current.shift();
          setPendingCount(queue.current.length);
          delay = 500;
        } catch (e) {
          if (e instanceof ApiError && e.status === 409) {
            const title = e.title;
            if (title === "Stale version") {
              // Another save (or a takeover) moved the version on. Re-read it and retry with a new key.
              const s = await api<AttemptState>(`/attempts/${id}`, { headers: headers() }).catch(() => null);
              if (s) {
                version.current = s.version;
                setWriteAccess(s.write_access);
                if (!s.write_access) break;
              }
              item.key = crypto.randomUUID();
              continue;
            }
            if (title === "Another device has this attempt") {
              setWriteAccess(false);
              break;
            }
            // Submitted or time over: nothing more will be accepted.
            finished.current = true;
            queue.current = [];
            forgetDevice(id);
            router.replace(`/attempts/${id}/result`);
            return;
          }
          if (e instanceof ApiError && e.status === 422) {
            queue.current.shift(); // an invalid answer can never succeed; drop it and keep the rest
            setSync("error");
            continue;
          }
          setSync(navigator.onLine ? "error" : "offline");
          await new Promise((r) => setTimeout(r, delay + Math.random() * delay));
          delay = Math.min(delay * 2, 15_000);
        }
      }
    } finally {
      running.current = false;
      setPendingCount(queue.current.length);
      if (!queue.current.length) setSync("saved");
      settle();
    }
  }, [api, id, headers, router]);

  const enqueue = useCallback(
    (qid: string, l: Local) => {
      const body = { answer: l.answer, marked: l.marked, time_spent_ms: Math.round(l.time_spent_ms), client_saved_at: new Date(Date.now() + offset.current).toISOString() };
      const existing = queue.current.findIndex((p, i) => i > 0 && p.qid === qid);
      if (existing >= 0) queue.current[existing] = { qid, body, key: crypto.randomUUID() };
      else queue.current.push({ qid, body, key: crypto.randomUUID() });
      setPendingCount(queue.current.length);
      void pump();
    },
    [pump],
  );

  const flush = useCallback(
    () =>
      new Promise<void>((resolve) => {
        if (!queue.current.length && !running.current) return resolve();
        flushWaiters.current.push(resolve);
        void pump();
      }),
    [pump],
  );

  useEffect(() => {
    const on = () => void pump();
    window.addEventListener("online", on);
    const vis = () => document.visibilityState === "visible" && void pump();
    document.addEventListener("visibilitychange", vis);
    const warn = (e: BeforeUnloadEvent) => {
      if (queue.current.length && !finished.current) e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("online", on);
      document.removeEventListener("visibilitychange", vis);
      window.removeEventListener("beforeunload", warn);
    };
  }, [pump]);

  // ------------------------------------------------------------ timer and navigation

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(t);
  }, []);

  const questions = useMemo(() => state?.questions ?? [], [state]);
  const current = questions[index];
  const deadline = state ? new Date(state.deadline).getTime() : 0;
  const remaining = state ? deadline - (now + skew) : 0;

  const update = useCallback(
    (qid: string, patch: Partial<Local>) => {
      const next = { ...(localRef.current[qid] ?? empty), ...patch, visited: true };
      commit({ ...localRef.current, [qid]: next });
      if (writeAccess) enqueue(qid, next);
    },
    [commit, enqueue, writeAccess],
  );

  /** Leave the current question: add the time spent on it and save. */
  const leave = useCallback(() => {
    if (!current) return;
    const spent = Date.now() - openedAt.current;
    openedAt.current = Date.now();
    const l = localRef.current[current.id] ?? empty;
    const next = { ...l, visited: true, time_spent_ms: l.time_spent_ms + spent };
    commit({ ...localRef.current, [current.id]: next });
    if (writeAccess && (spent > 1500 || !l.visited)) enqueue(current.id, next);
  }, [commit, current, enqueue, writeAccess]);

  const go = useCallback(
    (i: number) => {
      if (i < 0 || i >= questions.length || i === index) return;
      leave();
      const target = questions[i];
      if (target && !localRef.current[target.id]?.visited) {
        commit({ ...localRef.current, [target.id]: { ...(localRef.current[target.id] ?? empty), visited: true } });
      }
      setIndex(i);
      setPaletteOpen(false);
      document.getElementById("question-top")?.focus();
    },
    [leave, questions, index, commit],
  );

  const submit = useCallback(async () => {
    if (submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    setSubmitError(null);
    leave();
    try {
      await Promise.race([flush(), new Promise((r) => setTimeout(r, 10_000))]);
      await api(`/attempts/${id}/submit`, { method: "POST", headers: headers() });
      finished.current = true;
      forgetDevice(id);
      router.replace(`/attempts/${id}/result`);
    } catch (e) {
      setSubmitError(e);
      setSubmitting(false);
      submittingRef.current = false;
    }
  }, [api, flush, headers, id, leave, router]);

  // Time over: send what is queued (the server accepts saves stamped before the
  // deadline for a short grace period) and submit.
  const autoSubmitted = useRef(false);
  useEffect(() => {
    if (state && writeAccess && remaining <= 0 && !autoSubmitted.current) {
      autoSubmitted.current = true;
      void submit();
    }
  }, [remaining, state, writeAccess, submit]);

  const takeover = async () => {
    try {
      const s = await api<AttemptState>(`/attempts/${id}/takeover`, { method: "POST" });
      adopt(s);
      void pump();
    } catch (e) {
      setLoadError(e);
    }
  };

  // Keyboard: ← → move between questions (outside text fields).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t.tagName === "INPUT" && (t as HTMLInputElement).type !== "radio" && (t as HTMLInputElement).type !== "checkbox") return;
      if (t.tagName === "TEXTAREA" || e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.key === "ArrowRight") go(index + 1);
      else if (e.key === "ArrowLeft") go(index - 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go, index]);

  // ------------------------------------------------------------ render

  if (loadError) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <ErrorNotice error={loadError} retry={() => { setLoadError(null); void load(); }} />
        <Link href="/mocks" className="mt-4 inline-block text-sm font-medium text-primary hover:underline">Back to mock tests</Link>
      </div>
    );
  }
  if (!state || !current) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16">
        <Loading rows={5} />
      </div>
    );
  }

  const counts = questions.reduce(
    (c, q) => {
      const l = local[q.id] ?? empty;
      const a = attempted(l.answer);
      if (a) c.answered++;
      if (l.marked) c.marked++;
      if (!l.visited) c.notVisited++;
      else if (!a) c.notAnswered++;
      return c;
    },
    { answered: 0, marked: 0, notVisited: 0, notAnswered: 0 },
  );
  const l = local[current.id] ?? empty;
  const low = remaining < 5 * 60_000;
  const minuteLeft = Math.ceil(remaining / 60_000);

  const palette = (
    <Palette
      questions={questions.map((q) => ({ id: q.id, position: q.position, subject: q.subject }))}
      local={local}
      index={index}
      onPick={go}
      counts={counts}
    />
  );

  return (
    <div className="flex min-h-dvh flex-col bg-page">
      {/* Toolbar: title, sync state, timer, submit. Always visible. */}
      <header className="sticky top-0 z-30 border-b border-primary-deep bg-primary text-white">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-3 px-3 sm:px-5">
          <Logo className="hidden size-7 rounded ring-1 ring-white/25 sm:block" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold sm:text-base">{state.title}</p>
            <SyncStatus sync={sync} pending={pendingCount} online={online} readOnly={!writeAccess} />
          </div>
          <div
            className={cx("rounded-md px-2.5 py-1 font-mono text-lg font-semibold tabular-nums sm:text-xl", low ? "bg-accent text-primary-deep" : "bg-white/10")}
            role="timer"
            aria-label={`Time remaining ${clock(remaining)}`}
          >
            {clock(remaining)}
          </div>
          <span className="sr-only" aria-live="polite">
            {minuteLeft === 5 || minuteLeft === 1 ? `${minuteLeft} minute${minuteLeft === 1 ? "" : "s"} remaining` : ""}
          </span>
          <Button variant="accent" size="sm" onClick={() => setConfirmOpen(true)} disabled={!writeAccess || submitting} className="hidden sm:inline-flex">
            Submit test
          </Button>
        </div>
      </header>

      {!writeAccess && (
        <div className="border-b border-warning/40 bg-warning-soft">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm text-warning-ink">
            <span className="flex items-center gap-2">
              <AlertTriangle className="size-4 shrink-0" aria-hidden />
              This test is open on another device. You can read it here; take over to keep answering on this device.
            </span>
            <Button size="sm" variant="secondary" onClick={takeover}>
              <RefreshCw className="size-4" aria-hidden /> Continue on this device
            </Button>
          </div>
        </div>
      )}

      <div className="mx-auto grid w-full max-w-7xl flex-1 gap-5 px-3 py-4 pb-28 sm:px-5 lg:grid-cols-[1fr_300px] lg:pb-6">
        <main className="min-w-0">
          <article className="rounded-lg border border-line bg-content">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-4 py-3 text-sm sm:px-6">
              <h1 id="question-top" tabIndex={-1} className="font-semibold text-primary-deep outline-none">
                Question {current.position} <span className="font-normal text-muted">of {questions.length}</span>
              </h1>
              <span className="text-muted">{qtypeLabel[current.qtype]}</span>
              <span className="tabular-nums text-muted">
                +{num(current.marks)}
                {state.negative_marking && Number(current.negative_marks) > 0 && <> / −{num(current.negative_marks)}</>}
              </span>
              {current.subject && <span className="text-muted">{current.subject}</span>}
              {current.origin === "PRIVATE_UPLOAD" && <Badge tone="primary">From your upload</Badge>}
              {current.is_demo && <DemoBadge />}
              {l.marked && (
                <Badge tone="accent" className="ml-auto">
                  <Bookmark className="size-3" aria-hidden /> Marked for review
                </Badge>
              )}
            </div>
            <div className="space-y-6 px-4 py-5 sm:px-6 sm:py-6">
              <p className="prose-q">{current.stem}</p>
              <AnswerInput
                key={current.id}
                qid={current.id}
                qtype={current.qtype}
                options={current.options}
                value={l.answer}
                disabled={!writeAccess}
                onChange={(a) => update(current.id, { answer: a })}
              />
            </div>
            <div className="flex flex-wrap items-center gap-2 border-t border-line px-4 py-3 sm:px-6">
              <Button variant="ghost" size="sm" onClick={() => update(current.id, { answer: null })} disabled={!writeAccess || !attempted(l.answer)}>
                Clear response
              </Button>
              <Button variant="secondary" size="sm" onClick={() => update(current.id, { marked: !l.marked })} disabled={!writeAccess} aria-pressed={l.marked}>
                <Bookmark className="size-4" aria-hidden /> {l.marked ? "Unmark" : "Mark for review"}
              </Button>
              <div className="ml-auto hidden gap-2 sm:flex">
                <Button variant="secondary" size="sm" onClick={() => go(index - 1)} disabled={index === 0}>
                  <ChevronLeft className="size-4" aria-hidden /> Previous
                </Button>
                <Button size="sm" onClick={() => (index === questions.length - 1 ? setConfirmOpen(true) : go(index + 1))} disabled={index === questions.length - 1 && !writeAccess}>
                  {index === questions.length - 1 ? "Finish" : "Save & next"} <ChevronRight className="size-4" aria-hidden />
                </Button>
              </div>
            </div>
          </article>
          <p className="mt-3 hidden text-xs text-muted sm:block">Tip: use ← and → to move between questions. Every change is saved automatically.</p>
        </main>

        <aside className="hidden lg:block">
          <div className="sticky top-20">{palette}</div>
        </aside>
      </div>

      {/* Mobile action bar and palette sheet. */}
      <div className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-content/95 px-3 py-2.5 backdrop-blur lg:hidden" style={{ paddingBottom: "max(0.625rem, env(safe-area-inset-bottom))" }}>
        <div className="mx-auto flex max-w-3xl items-center gap-2">
          <Button variant="secondary" onClick={() => go(index - 1)} disabled={index === 0} aria-label="Previous question" className="h-12 w-12 px-0">
            <ChevronLeft className="size-5" />
          </Button>
          <Button variant="secondary" onClick={() => setPaletteOpen(true)} className="h-12 flex-1">
            <Grid3x3 className="size-4" aria-hidden /> {counts.answered}/{questions.length} answered
          </Button>
          {index === questions.length - 1 ? (
            <Button variant="accent" onClick={() => setConfirmOpen(true)} disabled={!writeAccess} className="h-12 px-4">
              Submit
            </Button>
          ) : (
            <Button onClick={() => go(index + 1)} aria-label="Next question" className="h-12 w-12 px-0">
              <ChevronRight className="size-5" />
            </Button>
          )}
        </div>
      </div>

      {paletteOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Question palette">
          <button className="absolute inset-0 bg-primary-deep/40" onClick={() => setPaletteOpen(false)} aria-label="Close palette" />
          <div className="absolute inset-x-0 bottom-0 max-h-[80dvh] overflow-y-auto rounded-t-lg bg-content p-4">
            <div className="mb-3 flex items-center justify-between">
              <p className="font-semibold">Questions</p>
              <button onClick={() => setPaletteOpen(false)} className="rounded-md p-2 hover:bg-soft" aria-label="Close">
                <X className="size-5" />
              </button>
            </div>
            {palette}
            <Button variant="accent" className="mt-4 w-full" onClick={() => { setPaletteOpen(false); setConfirmOpen(true); }} disabled={!writeAccess}>
              Submit test
            </Button>
          </div>
        </div>
      )}

      {confirmOpen && (
        <ConfirmSubmit
          counts={counts}
          total={questions.length}
          pending={pendingCount}
          busy={submitting}
          error={submitError}
          onCancel={() => setConfirmOpen(false)}
          onConfirm={submit}
        />
      )}
      {submitting && !confirmOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-primary-deep/50" role="status">
          <div className="flex items-center gap-3 rounded-lg bg-content px-5 py-4">
            <Loader2 className="size-5 animate-spin text-primary" aria-hidden /> Time is up — submitting your answers…
          </div>
        </div>
      )}
    </div>
  );
}

function subscribeOnline(cb: () => void): () => void {
  window.addEventListener("online", cb);
  window.addEventListener("offline", cb);
  return () => {
    window.removeEventListener("online", cb);
    window.removeEventListener("offline", cb);
  };
}

function SyncStatus({ sync, pending, online, readOnly }: { sync: Sync; pending: number; online: boolean; readOnly: boolean }) {
  let text: React.ReactNode;
  if (readOnly) text = "Read-only on this device";
  else if (!online || sync === "offline")
    text = (
      <>
        <CloudOff className="size-3" aria-hidden /> Offline — {pending} answer{pending === 1 ? "" : "s"} waiting to save
      </>
    );
  else if (sync === "saving" || pending)
    text = (
      <>
        <Loader2 className="size-3 animate-spin" aria-hidden /> Saving…
      </>
    );
  else if (sync === "error")
    text = (
      <>
        <AlertTriangle className="size-3" aria-hidden /> Retrying save…
      </>
    );
  else
    text = (
      <>
        <CheckCircle2 className="size-3" aria-hidden /> All answers saved
      </>
    );
  return (
    <p className="flex items-center gap-1 text-xs text-white/75" aria-live="polite">
      {text}
    </p>
  );
}

function Palette({
  questions,
  local,
  index,
  onPick,
  counts,
}: {
  questions: { id: string; position: number; subject: string | null }[];
  local: Record<string, Local>;
  index: number;
  onPick: (i: number) => void;
  counts: { answered: number; marked: number; notVisited: number; notAnswered: number };
}) {
  return (
    <div className="rounded-lg border border-line bg-content p-4">
      <dl className="mb-4 grid grid-cols-2 gap-2 text-xs">
        <Legend cls="border-success bg-success text-white" label="Answered" n={counts.answered} glyph="✓" />
        <Legend cls="border-error/60 bg-error-soft text-error" label="Not answered" n={counts.notAnswered} glyph="!" />
        <Legend cls="border-line bg-page text-ink" label="Not visited" n={counts.notVisited} glyph="" />
        <Legend cls="border-accent bg-accent-soft text-accent-ink" label="Marked" n={counts.marked} glyph="★" />
      </dl>
      <div className="grid grid-cols-5 gap-2" role="list" aria-label="Question palette">
        {questions.map((q, i) => {
          const l = local[q.id] ?? empty;
          const a = attempted(l.answer);
          const state = l.marked ? "marked" : a ? "answered" : l.visited ? "not answered" : "not visited";
          return (
            <button
              key={q.id}
              role="listitem"
              onClick={() => onPick(i)}
              aria-current={i === index ? "step" : undefined}
              aria-label={`Question ${q.position}, ${state}${l.marked && a ? ", answered" : ""}`}
              className={cx(
                "relative grid h-11 place-items-center rounded-md border text-sm font-semibold tabular-nums transition-colors",
                l.marked ? "border-accent bg-accent-soft text-accent-ink" : a ? "border-success bg-success text-white" : l.visited ? "border-error/60 bg-error-soft text-error" : "border-line bg-page text-ink hover:border-primary/60",
                i === index && "ring-2 ring-primary ring-offset-2",
              )}
            >
              {q.position}
              {l.marked && a && <span className="absolute right-0.5 top-0.5 size-2 rounded-full bg-success" aria-hidden />}
            </button>
          );
        })}
      </div>
    </div>
  );
}

function Legend({ cls, label, n, glyph }: { cls: string; label: string; n: number; glyph: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className={cx("grid size-5 place-items-center rounded-sm border text-[10px] font-bold", cls)} aria-hidden>
        {glyph}
      </span>
      <dt className="text-muted">{label}</dt>
      <dd className="ml-auto font-semibold tabular-nums">{n}</dd>
    </div>
  );
}

function ConfirmSubmit({
  counts,
  total,
  pending,
  busy,
  error,
  onCancel,
  onConfirm,
}: {
  counts: { answered: number; marked: number; notVisited: number; notAnswered: number };
  total: number;
  pending: number;
  busy: boolean;
  error: unknown;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.querySelector<HTMLElement>("button")?.focus();
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) onCancel();
      if (e.key === "Tab" && ref.current) {
        const f = [...ref.current.querySelectorAll<HTMLElement>("button:not([disabled])")];
        if (!f.length) return;
        const first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("keydown", esc);
      prev?.focus();
    };
  }, [busy, onCancel]);
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-primary-deep/50 p-4" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
      <div ref={ref} className="w-full max-w-md rounded-lg bg-content p-6 shadow-xl">
        <h2 id="confirm-title" className="font-serif text-xl font-semibold text-primary-deep">Submit the test?</h2>
        <p className="mt-1 text-sm text-muted">You cannot change answers after submitting.</p>
        <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
          <div className="rounded-md bg-success-soft p-3"><dt className="text-success">Answered</dt><dd className="text-xl font-semibold tabular-nums">{counts.answered}<span className="text-sm font-normal text-muted"> / {total}</span></dd></div>
          <div className="rounded-md bg-error-soft p-3"><dt className="text-error">Unanswered</dt><dd className="text-xl font-semibold tabular-nums">{total - counts.answered}</dd></div>
          <div className="rounded-md bg-accent-soft p-3"><dt className="text-accent-ink">Marked for review</dt><dd className="text-xl font-semibold tabular-nums">{counts.marked}</dd></div>
          <div className="rounded-md bg-soft p-3"><dt className="text-muted">Not visited</dt><dd className="text-xl font-semibold tabular-nums">{counts.notVisited}</dd></div>
        </dl>
        {pending > 0 && <div className="mt-4"><Notice tone="info">{pending} answer{pending === 1 ? " is" : "s are"} still saving; they will be sent first.</Notice></div>}
        {error ? <div className="mt-4"><ErrorNotice error={error} /></div> : null}
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="secondary" onClick={onCancel} disabled={busy}>Keep working</Button>
          <Button variant="accent" onClick={onConfirm} busy={busy}>Submit now</Button>
        </div>
      </div>
    </div>
  );
}

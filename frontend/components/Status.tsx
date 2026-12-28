"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import type { ApiErrorBody, Example, Step } from "@/lib/types";

export function Tick({ ok }: { ok: boolean }) {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" className={`tick shrink-0 ${ok ? "text-ok" : "text-bad"}`}>
      <path d={ok ? "M3 11l5 5L17 4" : "M4 4l12 12M16 4L4 16"} fill="none" stroke="currentColor" strokeWidth="2.5" />
    </svg>
  );
}

/** Explains a slow first request. The free database sleeps when idle. */
export function WakingNote() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 6000);
    return () => clearTimeout(timer);
  }, []);
  return slow ? <p className="text-muted">The free database may be waking up. This can take a few seconds.</p> : null;
}

export function Loading({ what }: { what: string }) {
  return (
    <div role="status" className="py-6">
      <p className="text-muted">Loading {what}…</p>
      <WakingNote />
    </div>
  );
}

const STEPS = [["plan", "Planning"], ["find", "Finding evidence"], ["write", "Writing"], ["check", "Checking"]] as const;

export function StepList({ steps }: { steps: Step[] }) {
  const repairing = steps.some((s) => s.name === "check");       // the first check found a problem
  const current = STEPS.findIndex(([name]) => !steps.some((s) => s.name === name));
  return (
    <div className="sheet p-4 sm:p-6">
      <p role="status" className="sr-only">{repairing ? "Fixing a claim" : STEPS[current]?.[1]}</p>
      <ol className="grid gap-2" aria-label="Progress">
        {STEPS.map(([name, label], n) => {
          const done = steps.filter((s) => s.name === name).at(-1);
          return (
            <li key={name} className="flex items-center gap-3">
              <span className="w-5">{done ? <Tick ok /> : null}</span>
              <span className={done ? "" : n === current ? "font-semibold" : "text-muted"}>
                {label}{n === current ? "…" : ""}
              </span>
              {done ? <span className="font-mono text-sm text-muted">{(done.ms / 1000).toFixed(1)} s</span> : null}
            </li>
          );
        })}
        {repairing ? <li className="ml-8 font-semibold">Fixing a claim that failed a check…</li> : null}
      </ol>
      <WakingNote />
    </div>
  );
}

export function ExampleLinks({ examples }: { examples: Example[] }) {
  return (
    <ul>
      {examples.map((e) => (
        <li key={e.id} className="border-b border-rule last:border-0">
          <Link href={`/a/${e.id}`} className="tap w-full py-2">{e.question}</Link>
        </li>
      ))}
    </ul>
  );
}

function errorText(error: ApiErrorBody) {
  const reset = error.retry_at
    ? ` New questions open again at ${new Date(error.retry_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.`
    : "";
  if (error.code === "NETWORK") return "Connection lost. Your question is still here.";
  if (error.code === "DAILY_LIMIT" || error.code === "AI_UNAVAILABLE") return "Today's free AI quota is used up, or the AI providers are not responding." + reset;
  return error.message + reset;
}

export function ErrorNotice({ error, onRetry, examples }: { error: ApiErrorBody; onRetry?: () => void; examples?: Example[] }) {
  const limited = ["DAILY_LIMIT", "AI_UNAVAILABLE", "VISITOR_LIMIT"].includes(error.code);
  const retry = onRetry && !["DAILY_LIMIT", "VISITOR_LIMIT", "INVALID_QUESTION", "NOT_FOUND"].includes(error.code);
  return (
    <div className="sheet border-l-4 border-l-bad p-4 sm:p-6">
      <p role="alert">{errorText(error)}</p>
      {retry ? <button type="button" className="btn mt-3" onClick={onRetry}>Try again</button> : null}
      {limited && examples?.length ? (
        <div className="mt-4">
          <p>These answers are ready to read:</p>
          <ExampleLinks examples={examples} />
        </div>
      ) : null}
    </div>
  );
}

"use client";
import { useId, useState } from "react";
import { ApiError, checkClaim } from "@/lib/api";
import { EDITS, explain } from "@/lib/text";
import type { Issue } from "@/lib/types";
import { Tick } from "./Status";

type Result = { passed: boolean; issues: Issue[] } | { error: string };

export function BreakIt({ answerId, index, original }: { answerId: string; index: number; original: string }) {
  const [text, setText] = useState(original);
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const field = useId();

  function edit(value: string) {
    setText(value);
    setResult(null);                          // an old verdict must not sit next to new text
  }
  async function check() {
    setBusy(true);
    try {
      setResult(await checkClaim(answerId, index, text));
    } catch (e) {
      setResult({ error: e instanceof ApiError ? e.message : "Something went wrong. Please try again." });
    }
    setBusy(false);
  }

  return (
    <div className="mt-3 border-t border-rule pt-3">
      <label htmlFor={field} className="text-[0.9375rem]">Change this claim, then check it against the same evidence.</label>
      <textarea id={field} value={text} maxLength={600} rows={3} onChange={(e) => edit(e.target.value)} readOnly={busy}
        className="mt-2 block w-full rounded-sm border border-edge bg-page p-3" />
      <div className="mt-2 flex flex-wrap gap-2">
        {EDITS.map(({ label, apply }) => {
          const next = apply(text);
          return (
            <button key={label} type="button" className="btn" disabled={busy || next === null} onClick={() => next && edit(next)}>
              {label}
            </button>
          );
        })}
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" className="btn btn-main" disabled={busy || !text.trim()} onClick={check}>{busy ? "Checking…" : "Check"}</button>
        <button type="button" className="btn" disabled={busy || text === original} onClick={() => edit(original)}>Undo changes</button>
      </div>
      <div aria-live="polite" className="mt-3">
        {result === null ? null : "error" in result ? (
          <p className="text-bad">{result.error}</p>
        ) : result.passed ? (
          <div className="flex gap-2">
            <Tick ok />
            <p><strong className="text-ok">Verified.</strong>{" "}
              {text === original ? "This is the original claim." : "The fixed rules found no problem. They check numbers, companies, measures, periods and direction, but not every change of wording."}
            </p>
          </div>
        ) : (
          <div className="flex gap-2">
            <Tick ok={false} />
            <div>
              <p><strong className="text-bad">Failed.</strong> This claim would be removed.</p>
              <ul className="mt-1 grid gap-1">
                {result.issues.map((i, n) => (
                  <li key={n}>{explain(i)} <span className="text-muted">{i.detail}</span> <code className="font-mono text-sm text-muted">{i.code}</code></li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { explain } from "@/lib/text";
import type { Answer, Claim as ClaimType, Span } from "@/lib/types";
import { BreakIt } from "./BreakIt";
import { EvidenceCard } from "./EvidenceCard";
import { Tick } from "./Status";

const quotesFor = (id: string, claims: ClaimType[]) => claims.flatMap((c) => c.quotes).filter((q) => q.chunk === id).map((q) => q.text);

function Claim({ answer, index, active, setActive }: {
  answer: Answer; index: number; active: string | null; setActive: (id: string | null) => void;
}) {
  const claim = answer.claims[index]!;
  const [open, setOpen] = useState<string | null>(null);
  const [breaking, setBreaking] = useState(false);
  function select(id: string) {
    setActive(id);
    setOpen(open === id ? null : id);
    document.getElementById(`evidence-${id}`)?.scrollIntoView({ block: "nearest" });
  }
  return (
    <li className="grid grid-cols-[1.75rem_1fr] gap-x-3 border-b border-rule px-3 py-4 last:border-0 sm:grid-cols-[2rem_1fr] sm:px-4">
      <div className="border-r border-rule pt-1.5"><Tick ok /><span className="sr-only">Verified</span></div>
      <div className="min-w-0">
        <p className="text-[1.1875rem] leading-normal">{claim.text}</p>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          {claim.evidence.map((id) => {
            const e = answer.evidence[id];
            return e ? (
              <button key={id} type="button" onClick={() => select(id)} aria-expanded={open === id}
                onMouseEnter={() => setActive(id)} onMouseLeave={() => setActive(null)}
                onFocus={() => setActive(id)} onBlur={() => setActive(null)}
                aria-label={`Evidence ${id}: ${e.label}`} className="group tap min-w-11 justify-center">
                <span className={`rounded-sm border px-2 font-mono text-sm ${active === id ? "border-link bg-link text-surface" : "border-edge text-ink group-hover:border-ink"}`}>{id}</span>
              </button>
            ) : null;
          })}
          <button type="button" className="tap text-[0.9375rem] text-link underline underline-offset-[3px]" aria-expanded={breaking} onClick={() => setBreaking(!breaking)}>
            {breaking ? "Close" : "Try to break it"}
          </button>
        </div>
        {open ? (
          <div className="mt-2 wide:hidden">
            <EvidenceCard id={open} evidence={answer.evidence} quotes={quotesFor(open, answer.claims)} active />
          </div>
        ) : null}
        {breaking ? <BreakIt answerId={answer.id} index={index} original={claim.text} /> : null}
      </div>
    </li>
  );
}

function DroppedNotice({ answer }: { answer: Answer }) {
  if (!answer.dropped) return null;
  const one = answer.dropped === 1;
  return (
    <details className="sheet mt-4 px-4">
      <summary className="py-3">{answer.dropped} {one ? "claim was" : "claims were"} removed because {one ? "it" : "they"} did not match the evidence.</summary>
      <ul className="grid gap-3 pb-4">
        {answer.dropped_claims.map((c, n) => (
          <li key={n} className="flex gap-2">
            <Tick ok={false} />
            <div>
              <p><strong className="text-bad">Failed:</strong> <span className="text-muted line-through">{c.text}</span></p>
              {c.issues.map((i, k) => <p key={k} className="text-[0.9375rem]">{explain(i)} <span className="text-muted">{i.detail}</span></p>)}
            </div>
          </li>
        ))}
      </ul>
    </details>
  );
}

function TracePanel({ spans }: { spans: Span[] }) {
  const seconds = (ms: number) => `${(ms / 1000).toFixed(2)} s`;
  return (
    <details className="sheet mt-4 px-4">
      <summary className="py-3">How this answer was made</summary>
      <div className="overflow-x-auto pb-4" tabIndex={0} role="region" aria-label="Steps of this answer">
        <table className="data font-mono">
          <thead><tr><th scope="col">Step</th><th scope="col">Time</th><th scope="col">Model</th><th scope="col">Tokens in / out</th><th scope="col">Note</th></tr></thead>
          <tbody>
            {spans.map((s, n) => (
              <tr key={n}>
                <th scope="row">{s.name}</th>
                <td className="whitespace-nowrap">{seconds(s.ms)}</td>
                <td>{s.model ?? "none"}</td>
                <td>{s.model ? `${s.input_tokens} / ${s.output_tokens}` : "0"}</td>
                <td className="min-w-48">{s.note ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

export function AnswerView({ answer, focus = false, heading: Heading = "h2", onSuggest }: {
  answer: Answer; focus?: boolean; heading?: "h1" | "h2"; onSuggest?: (question: string) => void;
}) {
  const [active, setActive] = useState<string | null>(null);
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (focus) title.current?.focus();
  }, [focus, answer.id]);
  const ids = Object.keys(answer.evidence);
  const suggestion = answer.refusal?.suggestion;

  return (
    <article>
      <Heading ref={title} tabIndex={-1}>{answer.question}</Heading>
      <p className="mt-1 text-sm text-muted">
        {answer.cached ? "Saved answer from " : "Answered "}{answer.created_at.slice(0, 10)}{" · "}
        <Link href={`/a/${answer.id}`} className="tap">Link to this answer</Link>
      </p>
      <div className={ids.length ? "mt-3 grid gap-6 wide:grid-cols-[3fr_2fr]" : "mt-3"}>
        <div className="min-w-0">
          {answer.refusal ? (
            <div className="sheet p-4 sm:p-6">
              <p>{answer.refusal.message}</p>
              {suggestion ? (
                <p className="mt-2">You could ask:{" "}
                  {onSuggest
                    ? <button type="button" onClick={() => onSuggest(suggestion)} className="tap text-left text-link underline underline-offset-[3px]">{suggestion}</button>
                    : <Link href={`/?q=${encodeURIComponent(suggestion)}`}>{suggestion}</Link>}
                </p>
              ) : null}
            </div>
          ) : (
            <ol className="sheet">
              {answer.claims.map((_, n) => <Claim key={`${answer.id}-${n}`} answer={answer} index={n} active={active} setActive={setActive} />)}
            </ol>
          )}
          {answer.missing.length || answer.incomplete ? (
            <div className="mt-4 border-l-4 border-edge pl-4">
              <p>{answer.refusal ? "What is missing:" : "Part of the question is not answered by the loaded filings."}</p>
              <ul>{answer.missing.map((m) => <li key={m} className="text-muted">{m}</li>)}</ul>
            </div>
          ) : null}
          <DroppedNotice answer={answer} />
          <TracePanel spans={answer.trace} />
        </div>
        {ids.length ? (
          <aside aria-label="Evidence" className="hidden wide:block">
            <div className="sticky top-4 grid max-h-[calc(100vh-2rem)] gap-3 overflow-y-auto p-1" tabIndex={0} role="region" aria-label="All evidence">
              {ids.map((id) => (
                <EvidenceCard key={id} id={id} domId={`evidence-${id}`} evidence={answer.evidence} quotes={quotesFor(id, answer.claims)} active={active === id} />
              ))}
            </div>
          </aside>
        ) : null}
      </div>
    </article>
  );
}


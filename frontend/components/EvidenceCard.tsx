import type { Evidence } from "@/lib/types";
import { findQuote } from "@/lib/text";

const isSec = (url?: string | null): url is string => !!url && url.startsWith("https://www.sec.gov/");
const date = (d: string) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-US", { dateStyle: "medium", timeZone: "UTC" });

function Formula({ op, inputs, all, result }: { op: string; inputs: string[]; all: Record<string, Evidence>; result: string }) {
  const [a, b] = inputs;
  const text =
    op === "pct_change" ? `(${a} − ${b}) ÷ ${b} × 100` : op === "share_pct" ? `${a} ÷ ${b} × 100` : inputs.join(op === "sum" ? " + " : " − ");
  return (
    <>
      <p className="font-mono text-[0.9375rem]">{text} = {result}</p>
      <dl className="mt-2 grid gap-1 text-[0.9375rem]">
        {inputs.map((i) => {
          const e = all[i];
          return e && e.kind !== "chunk" ? (
            <div key={i} className="flex flex-wrap gap-x-2">
              <dt className="font-mono text-muted">{i}</dt>
              <dd>{e.label}: <span className="font-mono">{e.display}</span></dd>
            </div>
          ) : null;
        })}
      </dl>
    </>
  );
}

/** Highlights the first quote and shows some text around it. The rest opens on request. */
function Passage({ content, quotes }: { content: string; quotes: string[] }) {
  const found = quotes.map((q) => findQuote(content, q)).filter((x) => x !== null).sort((a, b) => a[0] - b[0]);
  const first = found[0];
  if (!first) return <p className="whitespace-pre-line text-[0.9375rem]">{content}</p>;
  const parts = (from: number, to: number) => {
    const out = [];
    let at = from;
    for (const [s, e] of found) {
      if (s < at || e > to) continue;
      out.push(content.slice(at, s), <mark key={s}>{content.slice(s, e)}</mark>);
      at = e;
    }
    return [...out, content.slice(at, to)];
  };
  const from = Math.max(0, first[0] - 160);
  const to = Math.min(content.length, found.at(-1)![1] + 160);
  return (
    <>
      <blockquote className="whitespace-pre-line text-[0.9375rem]">{from > 0 ? "…" : ""}{parts(from, to)}{to < content.length ? "…" : ""}</blockquote>
      {from > 0 || to < content.length ? (
        <details className="mt-1">
          <summary className="py-2.5 text-sm text-link">Whole passage</summary>
          <p className="whitespace-pre-line text-[0.9375rem]">{parts(0, content.length)}</p>
        </details>
      ) : null}
    </>
  );
}

export function EvidenceCard({ id, evidence, quotes, active, domId }: {
  id: string; evidence: Record<string, Evidence>; quotes: string[]; active: boolean; domId?: string;
}) {
  const e = evidence[id];
  if (!e) return null;
  return (
    <section id={domId} aria-label={`Evidence ${id}`} className={`evidence sheet border-l-4 p-4 ${active ? "border-link" : "border-l-edge"}`}>
      <h3 className="text-[0.9375rem]"><span className="mr-2 font-mono text-muted">{id}</span>{e.label}</h3>
      <div className="mt-2">
        {e.kind === "fact" ? (
          <>
            <p className="font-mono text-xl font-medium">{e.display}</p>
            <p className="mt-1 text-sm text-muted">
              {e.start_date ? `${date(e.start_date)} to ${date(e.end_date)}` : `At ${date(e.end_date)}`}
              <br />SEC tag <span className="font-mono break-all">{e.concept}</span>
            </p>
          </>
        ) : e.kind === "calc" ? (
          <>
            <Formula op={e.op} inputs={e.inputs} all={evidence} result={e.display} />
            <p className="mt-2 text-sm text-muted">{e.note.charAt(0).toUpperCase() + e.note.slice(1)}</p>
          </>
        ) : (
          <Passage content={e.content} quotes={quotes} />
        )}
      </div>
      {isSec(e.url) ? (
        <a href={e.url} target="_blank" rel="noopener noreferrer" className="tap text-sm">
          Open the filing on sec.gov<span className="sr-only"> for {id}, in a new tab</span>
        </a>
      ) : null}
    </section>
  );
}

"use client";
import type { Evals, InjectionResult, Rate } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { ErrorNotice, Loading } from "./Status";

const rate = (r: Rate) => (r.total ? `${r.passed} of ${r.total} (${((100 * r.passed) / r.total).toFixed(1)}%)` : "not run yet");
const Empty = () => <p className="sheet mt-3 p-4">No evaluation has been run on this version yet.</p>;

function Table({ label, head, rows }: { label: string; head: string[]; rows: (string | number)[][] }) {
  return (
    <div className="sheet mt-3 overflow-x-auto" tabIndex={0} role="region" aria-label={label}>
      <table className="data">
        <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, n) => (
            <tr key={n}>{r.map((c, k) => (k === 0 ? <th key={k} scope="row">{c}</th> : <td key={k}>{c}</td>))}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const About = ({ run }: { run: { created_at: string; model: string; git_sha: string } }) => (
  <p className="mt-1 text-sm text-muted">Run on {run.created_at.slice(0, 10)}. Model: <span className="font-mono">{run.model}</span>. Code version: <span className="font-mono">{run.git_sha}</span>.</p>
);

function Injection({ title, result }: { title: string; result: InjectionResult | null }) {
  return (
    <>
      <h3 className="mt-6">{title}</h3>
      {result ? (
        <Table label={title} head={["Error injected", "Caught"]} rows={[
          ...Object.entries(result.by_kind).map(([kind, r]) => [`Wrong ${kind}`, rate({ passed: r.caught, total: r.injected })]),
          ["All injected errors", rate({ passed: result.caught, total: result.injected })],
          ["Correct claims wrongly rejected", rate({ passed: result.correct_rejected, total: result.claims })],
        ]} />
      ) : <p className="mt-2 text-muted">Not run yet.</p>}
    </>
  );
}

export function EvalResults() {
  const { data, error, retry } = useApi<Evals>("/evals/latest");
  if (error) return <ErrorNotice error={error} onRetry={retry} />;
  if (!data) return <Loading what="the results" />;
  const { golden, mutation } = data;
  const m = golden?.metrics;
  const failed = golden?.cases.filter((c) => !c.correct) ?? [];
  const missed = mutation?.cases ?? [];
  return (
    <>
      <section className="mt-10">
        <h2>Golden questions</h2>
        <p className="mt-1">Questions with a known answer, asked through the same code as the website. &quot;Verifier off&quot; counts the first draft, before any claim is checked.</p>
        {golden && m ? (
          <>
            <About run={golden} />
            <Table label="Golden question results" head={["Measure", "Verifier on", "Verifier off"]} rows={[
              ["Correct value, facts and calculations", rate(m.values), rate(m.values_verifier_off)],
              ["Correct refusals", rate(m.refusals), rate(m.refusals_verifier_off)],
              ["Text questions answered from the right passage", rate(m.text), "does not apply"],
              ["Right passage among the first 5 found", rate(m.retrieval_hit_at_5), "does not apply"],
              ["Claims dropped", rate(m.claims_dropped), "does not apply"],
              ...(m.pipeline_seconds ? [["Pipeline time on Kaggle, median and 95th percentile", `${m.pipeline_seconds.median} s and ${m.pipeline_seconds.p95} s`, "does not apply"]] : []),
            ]} />
            {m.text_waiting_for_a_person ? <p className="mt-2 text-muted">{m.text_waiting_for_a_person} text questions are not scored, because a person has not written their expected passage yet.</p> : null}
            <h3 className="mt-6">Failed questions</h3>
            {failed.length ? (
              <Table label="Failed questions" head={["Question", "Expected", "What TenProof said"]} rows={failed.map((c) => [
                c.question, c.expected ?? "a refusal", c.claims.map((x) => x.text).join(" ") || "Refused"])} />
            ) : <p className="mt-2">None in this run.</p>}
          </>
        ) : <Empty />}
      </section>
      <section className="mt-10">
        <h2>Injected errors</h2>
        <p className="mt-1">Correct claims are broken on purpose. The table shows how many of the broken ones the fixed rules caught. No AI is used.</p>
        {mutation ? (
          <>
            <About run={mutation} />
            <Injection title="One simple sentence per stored value" result={mutation.metrics.templates} />
            <Injection title="Claims written by the AI in the golden run" result={mutation.metrics.golden_claims} />
            <h3 className="mt-6">Errors that were missed</h3>
            {missed.length ? (
              <Table label="Missed errors" head={["Type", "Broken claim", "Original"]} rows={missed.map((c) => [c.kind, c.text, c.original ?? ""])} />
            ) : <p className="mt-2">None in this run.</p>}
          </>
        ) : <Empty />}
      </section>
    </>
  );
}

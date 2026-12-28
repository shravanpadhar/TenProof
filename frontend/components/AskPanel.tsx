"use client";
import { useEffect, useState } from "react";
import { ApiError, ask } from "@/lib/api";
import type { Answer, ApiErrorBody, Example, Step } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { AnswerView } from "./AnswerView";
import { ErrorNotice, ExampleLinks, Loading, StepList } from "./Status";

const MAX = 300;

function QuestionBox({ value, onChange, onAsk, busy }: { value: string; onChange: (v: string) => void; onAsk: () => void; busy: boolean }) {
  const length = value.trim().length;
  const ready = !busy && length >= 3 && length <= MAX;
  return (
    <form className="mt-6" onSubmit={(e) => { e.preventDefault(); if (ready) onAsk(); }}>
      <label htmlFor="question" className="font-semibold">Your question</label>
      <textarea id="question" value={value} rows={2} onChange={(e) => onChange(e.target.value)} aria-describedby="question-note"
        placeholder="How did Apple's revenue change in fiscal 2026?"
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            if (ready) onAsk();
          }
        }}
        className="mt-2 block w-full rounded-sm border border-edge bg-surface p-3 text-lg placeholder:text-muted" />
      <div className="mt-2 flex flex-wrap items-start gap-x-4 gap-y-2">
        <button type="submit" className="btn btn-main min-w-24" disabled={!ready}>{busy ? "Working…" : "Ask"}</button>
        <p id="question-note" className="min-w-56 flex-1 text-sm text-muted">
          Questions are saved and sent to an AI provider. Do not enter personal information.
        </p>
        {length >= 250 ? <p className={`font-mono text-sm ${length > MAX ? "text-bad" : "text-muted"}`}>{length} / {MAX}{length > MAX ? " Too long" : ""}</p> : null}
      </div>
    </form>
  );
}

function FirstExample({ id }: { id: string }) {
  const { data, error, retry } = useApi<Answer>(`/answers/${id}`);
  if (error) return <ErrorNotice error={error} onRetry={retry} />;
  return data ? <AnswerView answer={data} /> : <Loading what="the example" />;
}

export function AskPanel() {
  const [question, setQuestion] = useState("");
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState<ApiErrorBody | null>(null);
  const examples = useApi<Example[]>("/examples");
  const first = examples.data?.[0];
  // The first example is open on the page until a question is asked. An error lists the examples itself.
  const more = steps || error ? [] : (examples.data ?? []).slice(answer ? 0 : 1);

  // A refusal on /a/[id] links here with a suggested question.
  useEffect(() => {
    const suggested = new URLSearchParams(window.location.search).get("q");
    if (suggested) queueMicrotask(() => setQuestion(suggested.slice(0, MAX)));
  }, []);

  async function run(text = question) {
    setQuestion(text);
    setAnswer(null);
    setError(null);
    setSteps([]);
    try {
      setAnswer(await ask(text, (step) => setSteps((s) => [...(s ?? []), step])));
    } catch (e) {
      setError(e instanceof ApiError ? e.body : { code: "SERVER_ERROR", message: "Something went wrong. Please try again." });
    }
    setSteps(null);
  }

  return (
    <>
      <QuestionBox value={question} onChange={setQuestion} onAsk={() => run()} busy={steps !== null} />
      <div className="mt-10">
        {steps ? <StepList steps={steps} />
          : error ? <ErrorNotice error={error} onRetry={() => run()} examples={examples.data ?? []} />
          : answer ? <AnswerView answer={answer} focus onSuggest={run} />
          : examples.error ? <ErrorNotice error={examples.error} onRetry={examples.retry} />
          : !examples.data ? <Loading what="an example" />
          : first ? <section aria-label="Example answer"><p className="mb-1 text-muted">Example answer</p><FirstExample id={first.id} /></section>
          : <p className="text-muted">No example answers have been saved yet.</p>}
      </div>
      {more.length ? (
        <section className="mt-10" aria-labelledby="more">
          <h2 id="more">{answer ? "Examples" : "More examples"}</h2>
          <ExampleLinks examples={more} />
        </section>
      ) : null}
    </>
  );
}

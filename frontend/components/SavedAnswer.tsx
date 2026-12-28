"use client";
import Link from "next/link";
import type { Answer } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { AnswerView } from "./AnswerView";
import { ErrorNotice, Loading } from "./Status";

export function SavedAnswer({ id }: { id: string }) {
  const { data, error, retry } = useApi<Answer>(`/answers/${encodeURIComponent(id)}`);
  if (data) return <AnswerView answer={data} heading="h1" />;
  if (!error) return <><h1 className="sr-only">Saved answer</h1><Loading what="the answer" /></>;
  return (
    <>
      <h1 className="mb-4">{error.code === "NOT_FOUND" ? "Answer not found" : "The answer could not be loaded"}</h1>
      <ErrorNotice error={error} onRetry={retry} />
      <Link href="/" className="tap mt-3">Ask a question</Link>
    </>
  );
}

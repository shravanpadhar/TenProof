// Mirrors graph.finalise and main.public_answer in the backend.
export type Issue = { code: string; detail: string };
export type Quote = { chunk: string; text: string };
export type Claim = { text: string; evidence: string[]; quotes: Quote[]; issues: Issue[] };

type Common = { label: string; url?: string | null; fiscal_year?: number; fiscal_period?: string };
export type Fact = Common & {
  kind: "fact"; value: string; unit: string; display: string; metric: string; ticker: string;
  span: string; start_date: string | null; end_date: string; concept: string;
};
export type Calc = Common & {
  kind: "calc"; op: "pct_change" | "difference" | "share_pct" | "sum"; inputs: string[];
  value: string; unit: string; display: string; note: string;
};
export type Chunk = Common & { kind: "chunk"; content: string; ticker: string; form: string; section: string };
export type Evidence = Fact | Calc | Chunk;

export type Span = {
  name: string; ms: number; provider?: string; model?: string;
  input_tokens?: number; output_tokens?: number; note?: string;
};
export type Answer = {
  id: string; question: string; status: "verified" | "partial" | "refused"; claims: Claim[];
  evidence: Record<string, Evidence>; dropped: number; dropped_claims: Claim[]; missing: string[];
  incomplete: boolean; refusal: { reason: string; message: string; suggestion: string | null } | null;
  trace: Span[]; created_at: string; cached: boolean;
};
export type Example = { id: string; question: string; status: string };
export type Step = { name: string; status: "done"; ms: number };
export type ApiErrorBody = { code: string; message: string; retry_at?: string };

export type Rate = { passed: number; total: number };
export type InjectionResult = {
  claims: number; correct_rejected: number; injected: number; caught: number;
  by_kind: Record<string, { injected: number; caught: number }>;
};
type Run<M, C> = { git_sha: string; model: string; metrics: M; cases: C[]; created_at: string } | null;
export type GoldenCase = {
  id: string; kind: string; question: string; status: string; expected: string | null; correct: boolean; claims: Claim[];
};
export type GoldenMetrics = {
  values: Rate; values_verifier_off: Rate; refusals: Rate; refusals_verifier_off: Rate; text: Rate;
  retrieval_hit_at_5: Rate; text_waiting_for_a_person: number; claims_dropped: Rate;
  pipeline_seconds: { median: number; p95: number } | null;
};
export type MutationCase = { set: string; kind: string; text: string; original?: string };
export type Evals = {
  golden: Run<GoldenMetrics, GoldenCase>;
  mutation: Run<{ templates: InjectionResult; golden_claims: InjectionResult | null }, MutationCase>;
};

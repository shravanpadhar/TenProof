import type { Answer, ApiErrorBody, Issue, Step } from "./types";

export class ApiError extends Error {
  constructor(readonly body: ApiErrorBody) {
    super(body.message);
  }
}
const lost = () => new ApiError({ code: "NETWORK", message: "Connection lost." });

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw lost();
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(body?.code ? body : { code: "SERVER_ERROR", message: "Something went wrong. Please try again." });
  }
  return response;
}

const post = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export async function get<T>(path: string): Promise<T> {
  return (await request(path)).json();
}

export async function checkClaim(id: string, index: number, text: string): Promise<{ passed: boolean; issues: Issue[] }> {
  return (await request(`/answers/${encodeURIComponent(id)}/check`, post({ claim_index: index, text }))).json();
}

/** Reads the event stream. Resolves with the answer, or throws an ApiError. */
export async function ask(question: string, onStep: (step: Step) => void): Promise<Answer> {
  const response = await request("/ask", post({ question }));
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read().catch(() => {
      throw lost();
    });
    if (done) throw lost();
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const name = /^event: (.+)$/m.exec(block)?.[1];
      const data = /^data: (.+)$/m.exec(block)?.[1];
      if (!name || !data) continue;
      if (name === "answer") return JSON.parse(data);
      if (name === "error") throw new ApiError(JSON.parse(data));
      if (name === "step") onStep(JSON.parse(data));
    }
  }
}

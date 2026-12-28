import type { Issue } from "./types";

/** What each rule means, in plain words. */
const RULES: Record<string, string> = {
  NO_EVIDENCE: "Nothing is cited.",
  UNKNOWN_EVIDENCE: "It cites something that is not in the evidence.",
  UNFILLED_SLOT: "It points to a value that does not exist.",
  QUOTE_NOT_FOUND: "The quote is not word for word in the filing.",
  QUOTE_TOO_SHORT: "The quote is too short to prove anything.",
  MISSING_QUOTE: "A passage is cited without a quote.",
  NUMBER_NOT_IN_EVIDENCE: "A number does not match the evidence.",
  WRONG_COMPANY: "The company does not match the evidence.",
  WRONG_PERIOD: "The period does not match the evidence.",
  WRONG_METRIC: "The measure does not match the evidence.",
  WRONG_DIRECTION: "The direction is wrong: the change goes the other way.",
  NOT_SUPPORTED: "The quote does not fully support the wording.",
};
export const explain = (issue: Issue) => RULES[issue.code] ?? "A check failed.";

const QUOTES: Record<string, string> = { "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2212": "-" };

/** Simplifies text the way the verifier does, and remembers where each character came from. */
function simplify(text: string) {
  let out = "";
  const from: number[] = [];
  for (let i = 0; i < text.length; i++) {
    const c = text.charAt(i);
    const simple = /\s/.test(c) ? " " : (QUOTES[c] ?? c.toLowerCase().charAt(0));
    if (simple === " " && (out === "" || out.endsWith(" "))) continue;
    out += simple;
    from.push(i);
  }
  return { out: out.trimEnd(), from };
}

/** Start and end of a quote inside a passage, or null. */
export function findQuote(passage: string, quote: string): [number, number] | null {
  const p = simplify(passage);
  const q = simplify(quote).out;
  const at = q ? p.out.indexOf(q) : -1;
  return at < 0 ? null : [p.from[at]!, p.from[at + q.length - 1]! + 1];
}

// ---------- quick edits for "Try to break it". Each returns null when it does not apply. ----------
const NAMES = ["Apple", "Microsoft", "NVIDIA"];
const OPPOSITE: Record<string, string> = {
  rose: "fell", fell: "rose", grew: "shrank", shrank: "grew", increased: "decreased", decreased: "increased",
  up: "down", down: "up", higher: "lower", lower: "higher", climbed: "dropped", dropped: "climbed",
  declined: "increased", increase: "decrease", decrease: "increase",
};
export const EDITS: { label: string; apply: (text: string) => string | null }[] = [
  {
    label: "Change a digit",
    apply: (text) => {
      const m = /\$\d|\d(?=[\d.,]*\s?%)/.exec(text);
      if (!m) return null;
      const at = m.index + m[0].length - 1;
      return text.slice(0, at) + ((Number(text.charAt(at)) % 9) + 1) + text.slice(at + 1);
    },
  },
  {
    label: "Swap company",
    apply: (text) => {
      const old = NAMES.find((n) => text.includes(n));
      const other = NAMES.find((n) => !text.includes(n));
      return old && other ? text.replaceAll(old, other) : null;
    },
  },
  {
    label: "Change year",
    apply: (text) => {
      const m = /\b(?:FY\s?)?(20\d{2})\b/.exec(text);
      return m ? text.slice(0, m.index) + m[0].replace(m[1]!, String(Number(m[1]) - 4)) + text.slice(m.index + m[0].length) : null;
    },
  },
  {
    label: "Reverse direction",
    apply: (text) => {
      const m = new RegExp(`\\b(${Object.keys(OPPOSITE).join("|")})\\b`).exec(text);
      return m ? text.slice(0, m.index) + OPPOSITE[m[1]!] + text.slice(m.index + m[0].length) : null;
    },
  },
];

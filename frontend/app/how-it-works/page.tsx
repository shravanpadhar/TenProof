import type { Metadata } from "next";

export const metadata: Metadata = { title: "How it works" };

const STEPS = [
  ["Plan", "One AI call turns the question into a list of values, calculations and search phrases. Code checks that list against fixed names. The AI never writes a database query."],
  ["Find evidence", "Code looks up reported values (F), runs the calculations (K), and searches the filing text (C)."],
  ["Write", "A second AI call writes one to five claims. Where a value belongs, it writes a slot such as {{F1}}. It does not type the number."],
  ["Fill in", "Code replaces each slot with the stored value."],
  ["Check", "Fixed rules compare every number, company, measure, period and direction with the cited evidence. Quotes must be word for word. For claims based on text, one more AI call judges whether the quote supports the wording."],
  ["Repair or remove", "A failed claim gets one chance to be fixed. If it fails again, it is removed and counted. If nothing is left, there is no answer."],
] as const;
const LIMITS = [
  "A claim can cite two years and swap their values. Both values and both years are in the evidence, so the rules let it pass. Short claims lower this risk but do not remove it.",
  "Whether a quote supports a sentence is still judged by an AI model.",
  "The rules show that a claim matches the filing. They do not show that the filing is right.",
  "Segment values such as Azure or Data Center revenue come from filing text only.",
];

export default function HowItWorks() {
  return (
    <div className="max-w-[70ch]">
      <h1>How it works</h1>
      <p className="mt-3">An AI can write a fluent sentence with a wrong number in it. TenProof lets the AI write the sentence, but not the number, and then checks the finished sentence with rules that involve no AI.</p>
      <ol className="mt-8">
        {STEPS.map(([title, text], n) => (
          <li key={title} className="grid grid-cols-[2rem_1fr] border-t border-rule py-4">
            <span className="font-mono text-muted" aria-hidden="true">{n + 1}</span>
            <div><h2 className="text-lg">{title}</h2><p>{text}</p></div>
          </li>
        ))}
      </ol>
      <h2 className="mt-10">Known limits</h2>
      <ul className="mt-2 list-disc space-y-2 pl-5">{LIMITS.map((l) => <li key={l}>{l}</li>)}</ul>
      <h2 className="mt-10">Data</h2>
      <p className="mt-2">
        Filings and values come from <a href="https://www.sec.gov/edgar">SEC EDGAR</a>: the latest 10-K and three latest 10-Qs of Apple, Microsoft and
        NVIDIA, and reported values from fiscal 2022 on. Companies do not report a fourth quarter separately, so TenProof subtracts nine
        months from the full year and labels the result as calculated.
      </p>
      <h2 className="mt-10">Privacy</h2>
      <p className="mt-2">
        Questions and answers are saved, and anyone with the link can read an answer. Questions are sent to Google Gemini or Groq. Google may use
        free-tier input to improve its products, and people may review it, so do not enter personal information. Visitors in the EEA, the
        UK and Switzerland are served by Groq only. To count daily limits, TenProof stores a keyed hash of your address for a few days, never the
        address itself. There are no accounts, trackers or advertising.
      </p>
      <p className="mt-6 text-muted">TenProof does not give investment advice.</p>
    </div>
  );
}

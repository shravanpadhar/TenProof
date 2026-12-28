import type { Metadata } from "next";
import { EvalResults } from "@/components/EvalResults";

export const metadata: Metadata = { title: "Results" };

export default function EvalsPage() {
  return (
    <>
      <h1>How often is TenProof right?</h1>
      <p className="mt-3 max-w-[65ch]">These numbers come straight from the latest evaluation runs in the database. Failures are listed too.</p>
      <EvalResults />
    </>
  );
}

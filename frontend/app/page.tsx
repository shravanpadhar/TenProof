import { AskPanel } from "@/components/AskPanel";

export default function Home() {
  return (
    <>
      <h1>Ask Apple, Microsoft or NVIDIA filings. Get answers with proof.</h1>
      <p className="mt-3 max-w-[80ch]">Each number is matched to SEC data before you see it. Claims that fail are removed.</p>
      <AskPanel />
    </>
  );
}

import type { Metadata } from "next";
import { SavedAnswer } from "@/components/SavedAnswer";

export const metadata: Metadata = { title: "Answer", robots: { index: false } };

export default async function AnswerPage({ params }: { params: Promise<{ id: string }> }) {
  return <SavedAnswer id={(await params).id} />;
}

import type { Metadata } from "next";

import { ReviewQueue } from "./_components/review-queue";

export const metadata: Metadata = {
  title: "HITL Review Queue — TrialGuard",
  description: "Approve or reject low-confidence signals in the human-in-the-loop review queue.",
};

export default function Page() {
  return <ReviewQueue />;
}

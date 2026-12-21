import type { Metadata } from "next";

import { InstitutionalMemory } from "./_components/institutional-memory";

export const metadata: Metadata = {
  title: "Institutional Memory — TrialGuard",
  description: "Inspect agent reasoning rules and search past reasoning episodes.",
};

export default function Page() {
  return <InstitutionalMemory />;
}

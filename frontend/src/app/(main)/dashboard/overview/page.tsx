import type { Metadata } from "next";

import { OverviewDashboard } from "./_components/overview-dashboard";

export const metadata: Metadata = {
  title: "Overview — TrialGuard",
  description: "Live system health, signal counts, and recent integrity signals.",
};

export default function Page() {
  return <OverviewDashboard />;
}

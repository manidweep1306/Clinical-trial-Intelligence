import type { Metadata } from "next";

import { SponsorCredibility } from "./_components/sponsor-credibility";

export const metadata: Metadata = {
  title: "Sponsor Credibility — TrialGuard",
  description: "Search and sort sponsor credibility profiles and risk indicators.",
};

export default function Page() {
  return <SponsorCredibility />;
}

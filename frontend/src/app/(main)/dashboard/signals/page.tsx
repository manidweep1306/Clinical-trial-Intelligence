import type { Metadata } from "next";

import { SignalsRegistry } from "./_components/signals-registry";

export const metadata: Metadata = {
  title: "Signals Registry — TrialGuard",
  description: "Browse, filter, and inspect integrity signals detected across clinical trials.",
};

export default function Page() {
  return <SignalsRegistry />;
}

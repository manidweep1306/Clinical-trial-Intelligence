import type { Metadata } from "next";

import { AuditConsole } from "./_components/audit-console";

export const metadata: Metadata = {
  title: "Audit Console — MOSAIC+",
  description: "Run a full MOSAIC+ multi-agent clinical trial integrity audit.",
};

export default function Page() {
  return <AuditConsole />;
}

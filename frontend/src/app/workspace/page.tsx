import type { Metadata } from "next";

import { WorkspaceOverview } from "@/components/workspace/workspace-overview";

export const metadata: Metadata = {
  title: "Overview",
  description:
    "See your academic profile depth, session security, saved skills, interest domains, and delivery roadmap.",
};

export default function WorkspaceOverviewPage() {
  return <WorkspaceOverview />;
}

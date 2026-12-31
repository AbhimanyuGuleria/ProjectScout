import type { Metadata } from "next";

import { WorkspaceOverview } from "@/components/workspace/workspace-overview";

export const metadata: Metadata = {
  title: "Overview",
  description:
    "See your profile details, saved skills, topics, and recent activity in one place.",
};

export default function WorkspaceOverviewPage() {
  return <WorkspaceOverview />;
}

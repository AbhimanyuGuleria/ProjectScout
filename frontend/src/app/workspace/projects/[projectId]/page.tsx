import type { Metadata } from "next";

import { ProjectDetailView } from "@/components/workspace/project-detail-view";

export const metadata: Metadata = {
  title: "Project detail",
  description:
    "Inspect verified source facts, retrieval timestamps, derived tags, and heuristic estimates.",
};

export default async function ProjectDetailPage({
  params,
}: {
  params: Promise<{ projectId: string }>;
}) {
  const { projectId } = await params;
  return <ProjectDetailView projectId={projectId} />;
}

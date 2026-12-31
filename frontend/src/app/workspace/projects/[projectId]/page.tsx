import type { Metadata } from "next";

import { ProjectDetailView } from "@/components/workspace/project-detail-view";

export const metadata: Metadata = {
  title: "Project detail",
  description:
    "See what a project does, the skills it uses, its difficulty, estimated time, and where it came from.",
};

export default async function ProjectDetailPage({
  params,
}: {
  params: Promise<{ projectId: string }>;
}) {
  const { projectId } = await params;
  return <ProjectDetailView projectId={projectId} />;
}

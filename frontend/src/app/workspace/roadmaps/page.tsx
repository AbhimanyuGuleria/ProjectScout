import { Suspense } from "react";
import type { Metadata } from "next";

import { Skeleton } from "@/components/ui/spinner";
import { RoadmapsView } from "@/components/workspace/roadmaps-view";

export const metadata: Metadata = {
  title: "Learning gaps & roadmaps",
  description:
    "See what you need to learn for a project and follow a step-by-step learning plan.",
};

export default function RoadmapsPage() {
  return (
    <Suspense fallback={<Skeleton className="h-72 w-full rounded-3xl" />}>
      <RoadmapsView />
    </Suspense>
  );
}

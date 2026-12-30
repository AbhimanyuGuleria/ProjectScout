import { Suspense } from "react";
import type { Metadata } from "next";

import { Skeleton } from "@/components/ui/spinner";
import { RoadmapsView } from "@/components/workspace/roadmaps-view";

export const metadata: Metadata = {
  title: "Gap analysis & roadmaps",
  description:
    "Inspect profile-to-project gap analysis reports and ordered evidence-grounded learning roadmaps.",
};

export default function RoadmapsPage() {
  return (
    <Suspense fallback={<Skeleton className="h-72 w-full rounded-3xl" />}>
      <RoadmapsView />
    </Suspense>
  );
}

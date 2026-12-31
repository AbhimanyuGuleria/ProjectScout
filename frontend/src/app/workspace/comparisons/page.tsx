import { Suspense } from "react";
import type { Metadata } from "next";

import { Skeleton } from "@/components/ui/spinner";
import { ComparisonsView } from "@/components/workspace/comparisons-view";

export const metadata: Metadata = {
  title: "Project comparisons",
  description:
    "Compare saved projects side by side, with an optional AI summary when AI is available.",
};

export default function ComparisonsPage() {
  return (
    <Suspense fallback={<Skeleton className="h-72 w-full rounded-3xl" />}>
      <ComparisonsView />
    </Suspense>
  );
}

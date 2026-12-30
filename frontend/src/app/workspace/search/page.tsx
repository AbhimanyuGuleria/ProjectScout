import { Suspense } from "react";
import type { Metadata } from "next";

import { Skeleton } from "@/components/ui/spinner";
import { SearchExplorer } from "@/components/workspace/search-explorer";

export const metadata: Metadata = {
  title: "Search projects",
  description:
    "Search stored academic projects with hybrid retrieval and a deterministic weighted ranking breakdown.",
};

export default function WorkspaceSearchPage() {
  return (
    <Suspense fallback={<Skeleton className="h-72 w-full rounded-3xl" />}>
      <SearchExplorer />
    </Suspense>
  );
}

import { Suspense } from "react";
import type { Metadata } from "next";

import { Skeleton } from "@/components/ui/spinner";
import { SearchExplorer } from "@/components/workspace/search-explorer";

export const metadata: Metadata = {
  title: "Search projects",
  description:
    "Describe the project you want and get ranked results from GitHub, arXiv, and Hugging Face.",
};

export default function WorkspaceSearchPage() {
  return (
    <Suspense fallback={<Skeleton className="h-72 w-full rounded-3xl" />}>
      <SearchExplorer />
    </Suspense>
  );
}

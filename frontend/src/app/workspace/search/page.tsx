import type { Metadata } from "next";

import { SearchExplorer } from "@/components/workspace/search-explorer";

export const metadata: Metadata = {
  title: "Search projects",
  description:
    "Search stored academic projects with hybrid retrieval and a deterministic weighted ranking breakdown.",
};

export default function WorkspaceSearchPage() {
  return <SearchExplorer />;
}

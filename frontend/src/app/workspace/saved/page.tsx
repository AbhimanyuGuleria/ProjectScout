import type { Metadata } from "next";

import { SavedProjectsView } from "@/components/workspace/saved-projects-view";

export const metadata: Metadata = {
  title: "Saved projects",
  description:
    "Manage your saved academic projects and select 2 to 4 items to compare side by side.",
};

export default function SavedProjectsPage() {
  return <SavedProjectsView />;
}

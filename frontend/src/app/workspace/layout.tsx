import { Suspense } from "react";
import type { Metadata } from "next";

import {
  WorkspaceBootScreen,
  WorkspaceShell,
} from "@/components/workspace/workspace-shell";

export const metadata: Metadata = {
  title: "Workspace",
  description:
    "Your ProjectScout workspace: academic profile, ranked project search, skills, interest domains, and session overview.",
};

export default function WorkspaceLayout({
  children,
}: LayoutProps<"/workspace">) {
  return (
    <Suspense fallback={<WorkspaceBootScreen />}>
      <WorkspaceShell>{children}</WorkspaceShell>
    </Suspense>
  );
}

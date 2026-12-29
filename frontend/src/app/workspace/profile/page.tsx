import type { Metadata } from "next";

import { ProfileBuilder } from "@/components/workspace/profile-builder";

export const metadata: Metadata = {
  title: "Academic profile",
  description:
    "Build your academic profile: branch, specialization, goals, constraints, skills, and interest domains.",
};

export default function WorkspaceProfilePage() {
  return <ProfileBuilder />;
}

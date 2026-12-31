import type { Metadata } from "next";

import { ProfileBuilder } from "@/components/workspace/profile-builder";

export const metadata: Metadata = {
  title: "Your profile",
  description:
    "Tell us your branch, goals, time limits, skills, and favorite topics so we can find projects that fit you.",
};

export default function WorkspaceProfilePage() {
  return <ProfileBuilder />;
}

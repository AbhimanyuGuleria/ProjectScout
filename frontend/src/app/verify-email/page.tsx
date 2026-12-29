import { Suspense } from "react";
import type { Metadata } from "next";

import { AuthFormSkeleton, AuthShell } from "@/components/auth/auth-shell";
import { VerifyEmailForm } from "@/components/auth/verify-email-form";

export const metadata: Metadata = {
  title: "Verify email",
  description:
    "Verify your ProjectScout email address with a single-use verification token.",
};

export default function VerifyEmailPage() {
  return (
    <AuthShell>
      <Suspense fallback={<AuthFormSkeleton />}>
        <VerifyEmailForm />
      </Suspense>
    </AuthShell>
  );
}

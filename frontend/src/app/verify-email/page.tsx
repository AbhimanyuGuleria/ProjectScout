import { Suspense } from "react";
import type { Metadata } from "next";

import { AuthFormSkeleton, AuthShell } from "@/components/auth/auth-shell";
import { VerifyEmailForm } from "@/components/auth/verify-email-form";

export const metadata: Metadata = {
  title: "Verify email",
  description: "Confirm your email address for your ProjectScout account.",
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

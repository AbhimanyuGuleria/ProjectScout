"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowRight, CircleCheck, KeyRound, LayoutDashboard } from "lucide-react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { FormAlert } from "@/components/auth/form-feedback";
import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { TextField } from "@/components/ui/password-field";
import { api, describeError, fieldError, isApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/labels";
import { TOKEN_MAX_LENGTH, validateTokenInput } from "@/lib/validation";

interface VerifyErrors {
  token?: string;
  form?: string;
}

export function VerifyEmailForm() {
  const searchParams = useSearchParams();
  const [token, setToken] = useState(() => searchParams.get("token") ?? "");
  const [errors, setErrors] = useState<VerifyErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [verifiedAt, setVerifiedAt] = useState<string | null>(null);
  const { status, refresh } = useAuth();
  const { toast } = useToast();

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) {
      return;
    }
    const tokenError = validateTokenInput(token);
    if (tokenError) {
      setErrors({ token: tokenError });
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      const response = await api.auth.verifyEmail(token.trim());
      setVerifiedAt(response.verified_at);
      setToken("");
      toast({
        tone: "success",
        title: "Email verified",
        description: "Your email address is now confirmed on your account.",
      });
      if (status === "authenticated") {
        await refresh();
      }
    } catch (caught) {
      if (isApiError(caught) && caught.code === "INVALID_TOKEN") {
        setErrors({
          form: "This verification link is invalid, expired, or already used. You can still sign in — verifying is optional — or use a newer link from your email.",
        });
      } else if (isApiError(caught) && caught.status === 403) {
        setErrors({ form: caught.message });
      } else {
        setErrors({
          token: fieldError(caught, "token") ?? undefined,
          form: describeError(caught),
        });
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (verifiedAt) {
    return (
      <div className="glass-panel animate-fade-up rounded-[1.75rem] p-6 sm:p-8">
        <span className="grid size-12 place-items-center rounded-2xl border border-mint-400/30 bg-mint-400/10 text-mint-300">
          <CircleCheck aria-hidden="true" className="size-6" />
        </span>
        <p className="eyebrow mt-6 text-mint-300">Email verified</p>
        <h1 className="mt-2.5 text-2xl font-semibold tracking-[-0.03em] text-white">
          You&apos;re verified
        </h1>
        <p className="mt-3 text-sm leading-6.5 text-slate-300">
          Confirmed on {formatDateTime(verifiedAt)}. Your email address is now
          verified on your ProjectScout account.
        </p>
        <div className="mt-6 flex flex-col gap-2.5">
          {status === "authenticated" ? (
            <Link
              href="/workspace"
              className={buttonClasses({ size: "lg", className: "w-full" })}
            >
              <LayoutDashboard aria-hidden="true" className="size-4" />
              Open workspace
            </Link>
          ) : (
            <Link
              href="/login"
              className={buttonClasses({ size: "lg", className: "w-full" })}
            >
              Sign in to your account
              <ArrowRight aria-hidden="true" className="size-4" />
            </Link>
          )}
          <button
            type="button"
            onClick={() => setVerifiedAt(null)}
            className={buttonClasses({
              variant: "secondary",
              size: "md",
              className: "w-full",
            })}
          >
            Verify another link or token
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="animate-fade-up">
      <AuthHeading
        kicker="Email verification"
        title="Confirm your email address"
        description="Open the link in your verification email, or paste the code from the email below. Verifying is optional for signing in and can be done anytime."
      />
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {errors.form ? <FormAlert message={errors.form} /> : null}
        <TextField
          label="Verification token"
          name="token"
          value={token}
          onChange={(value) => {
            setToken(value);
            if (errors.token || errors.form) {
              setErrors((current) => ({ ...current, token: undefined, form: undefined }));
            }
          }}
          autoComplete="off"
          placeholder="Paste your verification code here"
          icon={<KeyRound aria-hidden="true" className="size-3.5" />}
          error={errors.token}
          hint="Paste the code from your email. It works only once and expires after 24 hours."
          disabled={submitting}
          autoCapitalize="none"
          spellCheck={false}
          maxLength={TOKEN_MAX_LENGTH}
        />
        <Button
          type="submit"
          size="lg"
          loading={submitting}
          loadingLabel="Verifying…"
          className="w-full"
        >
          Verify email
          <ArrowRight aria-hidden="true" className="size-4" />
        </Button>
      </form>
      <p className="mt-7 text-center text-sm text-slate-400">
        <Link
          href={status === "authenticated" ? "/workspace" : "/login"}
          className="font-medium text-signal-300 transition hover:text-signal-100"
        >
          {status === "authenticated" ? "Back to workspace" : "Back to sign in"}
        </Link>
      </p>
    </div>
  );
}

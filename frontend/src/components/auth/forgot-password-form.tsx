"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { ArrowRight, CircleCheck, Mail } from "lucide-react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { FormAlert } from "@/components/auth/form-feedback";
import { Button, buttonClasses } from "@/components/ui/button";
import { TextField } from "@/components/ui/password-field";
import { api, describeError, fieldError, isApiError } from "@/lib/api";
import { isValidEmail, normalizeEmail } from "@/lib/validation";

export function ForgotPasswordForm() {
  const [email, setEmail] = useState("");
  const [emailError, setEmailError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [acceptedMessage, setAcceptedMessage] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) {
      return;
    }
    const normalizedEmail = normalizeEmail(email);
    if (!normalizedEmail) {
      setEmailError("Enter your email address.");
      return;
    }
    if (!isValidEmail(normalizedEmail)) {
      setEmailError("Enter a valid email address.");
      return;
    }
    setEmailError(null);
    setFormError(null);
    setSubmitting(true);
    try {
      const response = await api.auth.requestPasswordReset(normalizedEmail);
      setAcceptedMessage(response.message);
    } catch (caught) {
      if (isApiError(caught) && caught.status === 403) {
        setFormError(caught.message);
      } else {
        setEmailError(fieldError(caught, "email"));
        setFormError(describeError(caught));
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (acceptedMessage) {
    return (
      <div className="glass-panel animate-fade-up rounded-[1.75rem] p-6 sm:p-8">
        <span className="grid size-12 place-items-center rounded-2xl border border-mint-400/30 bg-mint-400/10 text-mint-300">
          <CircleCheck aria-hidden="true" className="size-6" />
        </span>
        <p className="eyebrow mt-6 text-mint-300">Request accepted</p>
        <h1 className="mt-2.5 text-2xl font-semibold tracking-[-0.03em] text-white">
          Reset request received
        </h1>
        <p className="mt-3 text-sm leading-6.5 text-slate-300">
          {acceptedMessage}
        </p>
        <p className="mt-4 rounded-xl border border-white/[0.08] bg-ink-950/45 p-3.5 text-xs leading-5 text-slate-400">
          Reset instructions are only delivered when an email provider is
          configured for this deployment. Links expire after one hour and can
          be used once.
        </p>
        <div className="mt-6 flex flex-col gap-2.5">
          <Link
            href="/reset-password"
            className={buttonClasses({ size: "lg", className: "w-full" })}
          >
            Enter a reset token
            <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
          <Link
            href="/login"
            className={buttonClasses({
              variant: "secondary",
              size: "md",
              className: "w-full",
            })}
          >
            Back to sign in
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="animate-fade-up">
      <AuthHeading
        kicker="Account recovery"
        title="Reset your password"
        description="Tell us where to send reset instructions. For privacy, the response is always the same whether or not an account exists."
      />
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {formError ? <FormAlert message={formError} /> : null}
        <TextField
          label="Email address"
          type="email"
          name="email"
          value={email}
          onChange={(value) => {
            setEmail(value);
            setEmailError(null);
            setFormError(null);
          }}
          autoComplete="email"
          placeholder="you@university.edu"
          icon={<Mail aria-hidden="true" className="size-3.5" />}
          error={emailError}
          disabled={submitting}
          inputMode="email"
          autoCapitalize="none"
          spellCheck={false}
        />
        <Button
          type="submit"
          size="lg"
          loading={submitting}
          loadingLabel="Sending request…"
          className="w-full"
        >
          Request reset instructions
          <ArrowRight aria-hidden="true" className="size-4" />
        </Button>
      </form>
      <p className="mt-7 text-center text-sm text-slate-400">
        Remembered it?{" "}
        <Link
          href="/login"
          className="font-medium text-signal-300 transition hover:text-signal-100"
        >
          Back to sign in
        </Link>
      </p>
    </div>
  );
}

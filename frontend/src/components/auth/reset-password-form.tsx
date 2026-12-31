"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowRight, CircleCheck, KeyRound } from "lucide-react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { FormAlert } from "@/components/auth/form-feedback";
import { Button, buttonClasses } from "@/components/ui/button";
import { PasswordField, TextField } from "@/components/ui/password-field";
import { api, describeError, fieldError, isApiError } from "@/lib/api";
import {
  passwordChecks,
  PASSWORD_MAX_LENGTH,
  TOKEN_MAX_LENGTH,
  validateTokenInput,
} from "@/lib/validation";

interface ResetErrors {
  token?: string;
  password?: string;
  confirm?: string;
  form?: string;
}

export function ResetPasswordForm() {
  const searchParams = useSearchParams();
  const [token, setToken] = useState(() => searchParams.get("token") ?? "");
  const [newPassword, setNewPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<ResetErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [completed, setCompleted] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) {
      return;
    }
    const nextErrors: ResetErrors = {};
    const tokenError = validateTokenInput(token);
    if (tokenError) {
      nextErrors.token = tokenError;
    }

    if (!newPassword) {
      nextErrors.password = "Choose a new password.";
    } else if (newPassword.length > PASSWORD_MAX_LENGTH) {
      nextErrors.password = "Passwords can be at most 128 characters.";
    } else {
      const failed = passwordChecks(newPassword).find(
        (check) => check.required && !check.passed,
      );
      if (failed) {
        nextErrors.password =
          failed.id === "length"
            ? "Password must be 12–128 characters long."
            : "Password must not be only whitespace.";
      }
    }
    if (!confirm) {
      nextErrors.confirm = "Re-enter your new password.";
    } else if (confirm !== newPassword) {
      nextErrors.confirm = "Passwords do not match.";
    }

    setErrors(nextErrors);
    if (nextErrors.token || nextErrors.password || nextErrors.confirm) {
      return;
    }

    setSubmitting(true);
    try {
      await api.auth.confirmPasswordReset({ token: token.trim(), newPassword });
      setCompleted(true);
      setNewPassword("");
      setConfirm("");
    } catch (caught) {
      if (isApiError(caught) && caught.code === "INVALID_TOKEN") {
        setErrors({
          form: "This reset token is invalid or has expired. Request a new one if needed.",
        });
      } else if (isApiError(caught) && caught.status === 403) {
        setErrors({ form: caught.message });
      } else {
        setErrors({
          token: fieldError(caught, "token") ?? undefined,
          password: fieldError(caught, "new_password") ?? undefined,
          form: describeError(caught),
        });
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (completed) {
    return (
      <div className="glass-panel animate-fade-up rounded-[1.75rem] p-6 sm:p-8">
        <span className="grid size-12 place-items-center rounded-2xl border border-mint-400/30 bg-mint-400/10 text-mint-300">
          <CircleCheck aria-hidden="true" className="size-6" />
        </span>
        <p className="eyebrow mt-6 text-mint-300">Password reset</p>
        <h1 className="mt-2.5 text-2xl font-semibold tracking-[-0.03em] text-white">
          Your password is updated
        </h1>
        <p className="mt-3 text-sm leading-6.5 text-slate-300">
          All active sessions for your account were signed out to keep it
          secure. Sign in again with your new password.
        </p>
        <Link
          href="/login"
          className={buttonClasses({ size: "lg", className: "mt-6 w-full" })}
        >
          Continue to sign in
          <ArrowRight aria-hidden="true" className="size-4" />
        </Link>
      </div>
    );
  }

  return (
    <div className="animate-fade-up">
      <AuthHeading
        kicker="Choose a new password"
        title="Set your new password"
        description="Open the link in your reset email, or paste the code from the email below, then choose a strong password. All other devices will be signed out."
      />
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {errors.form ? <FormAlert message={errors.form} /> : null}

        <TextField
          label="Reset token"
          name="token"
          value={token}
          onChange={(value) => {
            setToken(value);
            if (errors.token || errors.form) {
              setErrors((current) => ({ ...current, token: undefined, form: undefined }));
            }
          }}
          autoComplete="off"
          placeholder="Paste your reset code here"
          icon={<KeyRound aria-hidden="true" className="size-3.5" />}
          error={errors.token}
          hint="Paste the code from your reset email. It works only once and expires after one hour."
          disabled={submitting}
          autoCapitalize="none"
          spellCheck={false}
          maxLength={TOKEN_MAX_LENGTH}
        />

        <PasswordField
          label="New password"
          name="new_password"
          value={newPassword}
          onChange={(value) => {
            setNewPassword(value);
            if (errors.password || errors.form) {
              setErrors((current) => ({
                ...current,
                password: undefined,
                form: undefined,
              }));
            }
          }}
          autoComplete="new-password"
          error={errors.password}
          hint="Use 12–128 characters. A longer mix of letters, numbers, and symbols is stronger."
          disabled={submitting}
        />

        <PasswordField
          label="Confirm new password"
          name="confirm_password"
          value={confirm}
          onChange={(value) => {
            setConfirm(value);
            if (errors.confirm || errors.form) {
              setErrors((current) => ({
                ...current,
                confirm: undefined,
                form: undefined,
              }));
            }
          }}
          autoComplete="new-password"
          error={errors.confirm}
          disabled={submitting}
        />

        <Button
          type="submit"
          size="lg"
          loading={submitting}
          loadingLabel="Updating password…"
          className="w-full"
        >
          Update password
          <ArrowRight aria-hidden="true" className="size-4" />
        </Button>
      </form>

      <div className="mt-7 flex flex-col items-center gap-2 text-center text-sm text-slate-400">
        <p>
          Need a new link?{" "}
          <Link
            href="/forgot-password"
            className="font-medium text-signal-300 transition hover:text-signal-100"
          >
            Request another reset
          </Link>
        </p>
        <Link
          href="/login"
          className="text-xs text-slate-500 transition hover:text-slate-300"
        >
          Back to sign in
        </Link>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, AtSign, CircleCheck, Mail } from "lucide-react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { FormAlert } from "@/components/auth/form-feedback";
import {
  GoogleSignInButton,
  useAuthProviders,
} from "@/components/auth/google-sign-in-button";
import { useAuth } from "@/components/providers/auth-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { PasswordField, TextField } from "@/components/ui/password-field";
import { api, describeError, fieldError, isApiError } from "@/lib/api";
import { useUsernameAvailability } from "@/lib/use-username-availability";
import {
  isValidEmail,
  isValidUsername,
  normalizeEmail,
  normalizeUsername,
  passwordChecks,
  passwordStrength,
  PASSWORD_MAX_LENGTH,
} from "@/lib/validation";
import { cn } from "@/lib/utils";

interface RegisterErrors {
  email?: string;
  username?: string;
  password?: string;
  confirm?: string;
  form?: string;
}

function PasswordGuidance({ password }: { password: string }) {
  const checks = passwordChecks(password);
  const strength = passwordStrength(password);
  const strengthMeta = {
    empty: { label: "Enter a password", bars: 0, color: "bg-white/10" },
    weak: { label: "Too weak", bars: 1, color: "bg-rose-400" },
    fair: { label: "Good enough", bars: 2, color: "bg-ember-300" },
    strong: { label: "Strong", bars: 3, color: "bg-mint-400" },
  }[strength];

  return (
    <div className="mt-3 rounded-2xl border border-white/[0.07] bg-ink-950/40 p-3.5">
      <div className="flex items-center justify-between gap-3">
        <div className="flex flex-1 items-center gap-1">
          {[1, 2, 3].map((segment) => (
            <span
              key={segment}
              className={cn(
                "h-1 flex-1 rounded-full transition-colors duration-300",
                segment <= strengthMeta.bars ? strengthMeta.color : "bg-white/10",
              )}
            />
          ))}
        </div>
        <span className="font-mono text-[10px] tracking-[0.1em] text-slate-400 uppercase">
          {strengthMeta.label}
        </span>
      </div>
      <ul className="mt-3 space-y-1.5">
        {checks.map((check) => (
          <li
            key={check.id}
            className={cn(
              "flex items-center gap-2 text-xs transition-colors",
              check.passed ? "text-mint-200" : "text-slate-500",
            )}
          >
            <CircleCheck
              aria-hidden="true"
              className={cn(
                "size-3.5 shrink-0 transition-opacity",
                check.passed ? "opacity-100" : "opacity-35",
              )}
            />
            <span>
              {check.label}
              {check.required ? "" : " (optional)"}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function RegisterForm() {
  const router = useRouter();
  const { status } = useAuth();
  const providers = useAuthProviders();
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<RegisterErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [acceptedMessage, setAcceptedMessage] = useState<string | null>(null);
  const usernameAvailability = useUsernameAvailability(username);

  useEffect(() => {
    if (status === "authenticated" && !acceptedMessage) {
      router.replace("/workspace");
    }
  }, [status, acceptedMessage, router]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) {
      return;
    }

    const nextErrors: RegisterErrors = {};
    const normalizedEmail = normalizeEmail(email);
    const normalizedUsername = normalizeUsername(username);
    if (!normalizedEmail) {
      nextErrors.email = "Enter your email address.";
    } else if (!isValidEmail(normalizedEmail)) {
      nextErrors.email = "Enter a valid email address.";
    }
    if (normalizedUsername && !isValidUsername(normalizedUsername)) {
      nextErrors.username =
        "Use 3–30 letters, numbers, dots, underscores, or hyphens.";
    } else if (normalizedUsername && usernameAvailability.status === "taken") {
      nextErrors.username =
        usernameAvailability.message ?? "That username is already taken.";
    }

    const checks = passwordChecks(password);
    if (!password) {
      nextErrors.password = "Choose a password.";
    } else if (password.length > PASSWORD_MAX_LENGTH) {
      nextErrors.password = "Passwords can be at most 128 characters.";
    } else {
      const failed = checks.find((check) => check.required && !check.passed);
      if (failed) {
        nextErrors.password =
          failed.id === "length"
            ? "Password must be 12–128 characters long."
            : "Password must not be only whitespace.";
      }
    }

    if (!confirm) {
      nextErrors.confirm = "Re-enter your password.";
    } else if (confirm !== password) {
      nextErrors.confirm = "Passwords do not match.";
    }

    setErrors(nextErrors);
    if (
      nextErrors.email ||
      nextErrors.username ||
      nextErrors.password ||
      nextErrors.confirm
    ) {
      return;
    }

    setSubmitting(true);
    try {
      const response = await api.auth.register({
        email: normalizedEmail,
        ...(normalizedUsername ? { username: normalizedUsername } : {}),
        password,
      });
      setAcceptedMessage(response.message);
      setPassword("");
      setConfirm("");
    } catch (caught) {
      if (isApiError(caught) && caught.status === 403) {
        setErrors({ form: caught.message });
      } else {
        setErrors({
          email: fieldError(caught, "email") ?? undefined,
          username: fieldError(caught, "username") ?? undefined,
          password: fieldError(caught, "password") ?? undefined,
          form: describeError(caught),
        });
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
        <p className="eyebrow mt-6 text-mint-300">Check your email</p>
        <h1 className="mt-2.5 text-2xl font-semibold tracking-[-0.03em] text-white">
          Account request received
        </h1>
        <p className="mt-3 text-sm leading-6.5 text-slate-300">
          {acceptedMessage}
        </p>
        <div className="mt-4 rounded-xl border border-white/[0.08] bg-ink-950/45 p-3.5 text-xs leading-5 text-slate-400">
          <p>
            <span className="font-medium text-slate-200">What to do next:</span>{" "}
            sign in with the email and password you just chose. If this is a new
            account, we&apos;ve also sent a verification link to your inbox —
            opening it is optional and can be done anytime.
          </p>
          <p className="mt-2">
            Can&apos;t find the email? Check your spam folder. On a local
            development setup, the verification token is printed in the server
            log instead of being emailed.
          </p>
        </div>
        <div className="mt-6 flex flex-col gap-2.5">
          <Link
            href="/login"
            className={buttonClasses({ size: "lg", className: "w-full" })}
          >
            Continue to sign in
            <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
          <Link
            href="/verify-email"
            className={buttonClasses({
              variant: "secondary",
              size: "md",
              className: "w-full",
            })}
          >
            I have a verification link or token
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="animate-fade-up">
      <AuthHeading
        kicker="Create your account"
        title="Start finding your project"
        description="One account for your profile, saved projects, comparisons, and learning plans."
      />

      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {errors.form ? <FormAlert message={errors.form} /> : null}

        {providers.googleEnabled ? (
          <>
            <GoogleSignInButton label="Sign up with Google" />
            <div className="flex items-center gap-3">
              <span className="h-px flex-1 bg-white/[0.08]" />
              <span className="font-mono text-[10px] tracking-[0.14em] text-slate-500 uppercase">
                Or use email &amp; username
              </span>
              <span className="h-px flex-1 bg-white/[0.08]" />
            </div>
          </>
        ) : null}

        <TextField
          label="Email address"
          type="email"
          name="email"
          value={email}
          onChange={(value) => {
            setEmail(value);
            if (errors.email || errors.form) {
              setErrors((current) => ({ ...current, email: undefined, form: undefined }));
            }
          }}
          autoComplete="email"
          placeholder="you@university.edu"
          icon={<Mail aria-hidden="true" className="size-3.5" />}
          error={errors.email}
          disabled={submitting}
          inputMode="email"
          autoCapitalize="none"
          spellCheck={false}
        />

        <TextField
          label="Username (optional)"
          type="text"
          name="username"
          value={username}
          onChange={(value) => {
            setUsername(value);
            if (errors.username || errors.form) {
              setErrors((current) => ({
                ...current,
                username: undefined,
                form: undefined,
              }));
            }
          }}
          autoComplete="username"
          placeholder="alex_dev"
          hint="You can sign in with either your username or email."
          icon={<AtSign aria-hidden="true" className="size-3.5" />}
          error={
            errors.username ??
            (usernameAvailability.status === "taken"
              ? usernameAvailability.message ?? undefined
              : undefined)
          }
          disabled={submitting}
          autoCapitalize="none"
          spellCheck={false}
        />
        {!errors.username && usernameAvailability.status === "checking" ? (
          <p className="-mt-3 text-xs text-slate-400">
            {usernameAvailability.message}
          </p>
        ) : !errors.username && usernameAvailability.status === "available" ? (
          <p className="-mt-3 text-xs text-emerald-300">
            {usernameAvailability.message}
          </p>
        ) : null}

        <div>
          <PasswordField
            label="Password"
            name="password"
            value={password}
            onChange={(value) => {
              setPassword(value);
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
            disabled={submitting}
          />
          <PasswordGuidance password={password} />
        </div>

        <PasswordField
          label="Confirm password"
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
          loadingLabel="Creating account…"
          className="w-full"
        >
          Create account
          <ArrowRight aria-hidden="true" className="size-4" />
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-slate-400">
        Already have an account?{" "}
        <Link
          href="/login"
          className="font-medium text-signal-300 transition hover:text-signal-100"
        >
          Sign in
        </Link>
      </p>
      <p className="mt-3 text-center text-xs leading-5 text-slate-500">
        By creating an account you agree to keep shared project sources
        attributed when you use them.
      </p>
    </div>
  );
}

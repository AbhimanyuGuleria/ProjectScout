"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowRight, Mail } from "lucide-react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { FormAlert } from "@/components/auth/form-feedback";
import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { PasswordField, TextField } from "@/components/ui/password-field";
import { api, describeError, fieldError, isApiError } from "@/lib/api";
import {
  isValidEmail,
  normalizeEmail,
  PASSWORD_MAX_LENGTH,
  safeNextPath,
} from "@/lib/validation";

interface LoginErrors {
  email?: string;
  password?: string;
  form?: string;
}

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));
  const { status, establish } = useAuth();
  const { toast } = useToast();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<LoginErrors>({});
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (status === "authenticated") {
      router.replace(nextPath);
    }
  }, [status, nextPath, router]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) {
      return;
    }

    const nextErrors: LoginErrors = {};
    const normalizedEmail = normalizeEmail(email);
    if (!normalizedEmail) {
      nextErrors.email = "Enter your email address.";
    } else if (!isValidEmail(normalizedEmail)) {
      nextErrors.email = "Enter a valid email address.";
    }
    if (!password) {
      nextErrors.password = "Enter your password.";
    } else if (password.length > PASSWORD_MAX_LENGTH) {
      nextErrors.password = "Passwords can be at most 128 characters.";
    }
    setErrors(nextErrors);
    if (nextErrors.email || nextErrors.password) {
      return;
    }

    setSubmitting(true);
    try {
      const session = await api.auth.login({ email: normalizedEmail, password });
      establish(session);
      toast({
        tone: "success",
        title: "Welcome back",
        description: "Your workspace is ready.",
      });
      router.replace(nextPath);
    } catch (caught) {
      if (isApiError(caught) && caught.status === 401) {
        setErrors({ form: "Invalid email or password." });
      } else if (isApiError(caught) && caught.status === 403) {
        setErrors({ form: caught.message });
      } else {
        setErrors({
          email: fieldError(caught, "email") ?? undefined,
          password: fieldError(caught, "password") ?? undefined,
          form: describeError(caught),
        });
      }
      setSubmitting(false);
    }
  }

  if (status === "authenticated") {
    return (
      <div className="space-y-4">
        <div className="skeleton h-8 w-2/3" />
        <div className="skeleton h-4 w-full" />
        <div className="skeleton h-11 w-full rounded-xl" />
        <p role="status" className="text-sm text-slate-400">
          You are already signed in. Opening your workspace…
        </p>
      </div>
    );
  }

  return (
    <div className="animate-fade-up">
      <AuthHeading
        kicker="Welcome back"
        title="Sign in to your workspace"
        description="Pick up your academic profile and stay ready for every capability as it comes online."
      />

      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {errors.form ? <FormAlert message={errors.form} /> : null}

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
            autoComplete="current-password"
            error={errors.password}
            disabled={submitting}
          />
          <div className="mt-2.5 flex justify-end">
            <Link
              href="/forgot-password"
              className="text-xs font-medium text-signal-300 transition hover:text-signal-100"
            >
              Forgot your password?
            </Link>
          </div>
        </div>

        <Button
          type="submit"
          size="lg"
          loading={submitting}
          loadingLabel="Signing in…"
          className="w-full"
        >
          Sign in
          <ArrowRight aria-hidden="true" className="size-4" />
        </Button>
      </form>

      <div className="my-7 flex items-center gap-3">
        <span className="h-px flex-1 bg-white/[0.08]" />
        <span className="font-mono text-[10px] tracking-[0.14em] text-slate-500 uppercase">
          New to ProjectScout?
        </span>
        <span className="h-px flex-1 bg-white/[0.08]" />
      </div>

      <Link
        href="/register"
        className={buttonClasses({
          variant: "secondary",
          size: "lg",
          className: "w-full",
        })}
      >
        Create an account
      </Link>

      <div className="mt-7 flex flex-col items-center gap-2 text-center text-xs text-slate-500">
        <p>
          Have a verification token?{" "}
          <Link
            href="/verify-email"
            className="font-medium text-slate-300 underline decoration-white/20 underline-offset-4 transition hover:text-signal-200"
          >
            Verify your email
          </Link>
        </p>
        <p>
          Session stays active for up to 30 days on this device unless you sign
          out.
        </p>
      </div>
    </div>
  );
}

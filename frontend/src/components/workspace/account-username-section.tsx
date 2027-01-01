"use client";

import { useState, type FormEvent } from "react";
import { AtSign, Check } from "lucide-react";

import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { TextField } from "@/components/ui/password-field";
import { api, describeError, fieldError } from "@/lib/api";
import { useUsernameAvailability } from "@/lib/use-username-availability";
import { isValidUsername, normalizeUsername } from "@/lib/validation";

export function AccountUsernameSection() {
  const { session, establish } = useAuth();
  const { toast } = useToast();
  const currentUsername = session?.user.username ?? "";

  const [username, setUsername] = useState(currentUsername);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const availability = useUsernameAvailability(username, currentUsername);

  if (!session) {
    return null;
  }

  const normalized = normalizeUsername(username);
  const dirty = normalized !== currentUsername;
  const blocked =
    availability.status === "taken" ||
    availability.status === "invalid" ||
    availability.status === "checking";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session || saving) {
      return;
    }
    if (!normalized) {
      setError("Enter a username to save.");
      return;
    }
    if (!isValidUsername(normalized)) {
      setError(
        "Use 3–30 letters, numbers, dots, underscores, or hyphens (start and end with a letter or number).",
      );
      return;
    }

    setSaving(true);
    setError(null);
    try {
      const updatedUser = await api.auth.updateUsername(normalized);
      establish({ ...session, user: updatedUser });
      setUsername(updatedUser.username ?? normalized);
      toast({
        tone: "success",
        title: "Username saved",
        description: `You can now sign in with @${updatedUser.username ?? normalized} or your email.`,
      });
    } catch (caught) {
      setError(fieldError(caught, "username") ?? describeError(caught));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card id="section-account" className="scroll-mt-24 p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl border border-violet-400/25 bg-violet-500/12 text-violet-300">
            <AtSign aria-hidden="true" className="size-5" />
          </span>
          <div>
            <h2 className="text-base font-semibold text-white">
              Account &amp; username
            </h2>
            <p className="mt-1 text-xs leading-5 text-slate-400">
              Pick a unique username so you can sign in with either your
              username or email.
            </p>
          </div>
        </div>
        {currentUsername ? (
          <Badge variant="success">
            <Check aria-hidden="true" className="size-3" />
            @{currentUsername}
          </Badge>
        ) : (
          <Badge variant="secondary">No username set</Badge>
        )}
      </div>

      <form
        onSubmit={handleSubmit}
        noValidate
        className="mt-5 flex flex-col gap-4 border-t border-white/[0.08] pt-5 sm:flex-row sm:items-end"
      >
        <div className="min-w-0 flex-1">
          <TextField
            label="Username"
            type="text"
            name="account_username"
            value={username}
            onChange={(value) => {
              setUsername(value);
              if (error) {
                setError(null);
              }
            }}
            autoComplete="username"
            placeholder="alex_dev"
            hint={`Linked email: ${session.user.email}`}
            icon={<AtSign aria-hidden="true" className="size-3.5" />}
            error={
              error ??
              (availability.status === "taken"
                ? availability.message ?? undefined
                : undefined)
            }
            disabled={saving}
            autoCapitalize="none"
            spellCheck={false}
          />
          {!error && availability.status === "checking" ? (
            <p className="mt-1.5 text-xs text-slate-400">
              {availability.message}
            </p>
          ) : !error && availability.status === "available" ? (
            <p className="mt-1.5 text-xs text-emerald-300">
              {availability.message}
            </p>
          ) : null}
        </div>
        <Button
          type="submit"
          size="md"
          disabled={!dirty || blocked}
          loading={saving}
          loadingLabel="Saving…"
          className="shrink-0 sm:mb-[22px]"
        >
          Save username
        </Button>
      </form>
    </Card>
  );
}

/** Pure client-side form helpers. The API remains the final authority. */

export const PASSWORD_MIN_LENGTH = 12;
export const PASSWORD_MAX_LENGTH = 128;
export const USERNAME_MIN_LENGTH = 3;
export const USERNAME_MAX_LENGTH = 30;
export const TOKEN_MIN_LENGTH = 20;
export const TOKEN_MAX_LENGTH = 512;
export const GOALS_MAX_LENGTH = 1000;
export const WEEKLY_HOURS_MIN = 1;
export const WEEKLY_HOURS_MAX = 80;
export const MAX_SKILLS = 50;
export const MAX_DOMAINS = 30;

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const USERNAME_PATTERN = /^[a-z0-9][a-z0-9_.-]{1,28}[a-z0-9]$/;

export function normalizeEmail(value: string): string {
  return value.trim().toLowerCase();
}

export function isValidEmail(value: string): boolean {
  return EMAIL_PATTERN.test(normalizeEmail(value));
}

export function normalizeUsername(value: string): string {
  return value.trim().toLowerCase();
}

export function isValidUsername(value: string): boolean {
  const cleaned = normalizeUsername(value);
  return (
    cleaned.length >= USERNAME_MIN_LENGTH &&
    cleaned.length <= USERNAME_MAX_LENGTH &&
    !cleaned.includes("@") &&
    USERNAME_PATTERN.test(cleaned)
  );
}

export type PasswordCheckId = "length" | "not-spaces" | "variety";

export interface PasswordCheck {
  id: PasswordCheckId;
  label: string;
  passed: boolean;
  required: boolean;
}

export function passwordChecks(password: string): PasswordCheck[] {
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((pattern) =>
    pattern.test(password),
  ).length;
  return [
    {
      id: "length",
      label: `${PASSWORD_MIN_LENGTH}–${PASSWORD_MAX_LENGTH} characters`,
      passed:
        password.length >= PASSWORD_MIN_LENGTH &&
        password.length <= PASSWORD_MAX_LENGTH,
      required: true,
    },
    {
      id: "not-spaces",
      label: "Not only whitespace",
      passed: password.trim().length > 0,
      required: true,
    },
    {
      id: "variety",
      label: "Mix letters, numbers, or symbols for extra strength",
      passed: classes >= 3 && password.length >= 14,
      required: false,
    },
  ];
}

export function isStrongEnoughPassword(password: string): boolean {
  return passwordChecks(password)
    .filter((check) => check.required)
    .every((check) => check.passed);
}

export type PasswordStrength = "empty" | "weak" | "fair" | "strong";

export function passwordStrength(password: string): PasswordStrength {
  if (!password) {
    return "empty";
  }
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((pattern) =>
    pattern.test(password),
  ).length;
  if (!isStrongEnoughPassword(password)) {
    return "weak";
  }
  if (password.length >= 16 && classes >= 3) {
    return "strong";
  }
  return "fair";
}

export function validateTokenInput(token: string): string | null {
  const trimmed = token.trim();
  if (!trimmed) {
    return "Paste the token from your verification or reset message.";
  }
  if (trimmed.length < TOKEN_MIN_LENGTH || trimmed.length > TOKEN_MAX_LENGTH) {
    return `Tokens are between ${TOKEN_MIN_LENGTH} and ${TOKEN_MAX_LENGTH} characters long.`;
  }
  return null;
}

/** Only allow same-origin relative paths as post-auth redirect targets. */
export function safeNextPath(raw: string | null | undefined): string {
  if (!raw) {
    return "/workspace";
  }
  if (!raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) {
    return "/workspace";
  }
  if (raw.startsWith("/login") || raw.startsWith("/register")) {
    return "/workspace";
  }
  return raw;
}

export function loginHref(nextPath?: string | null): string {
  if (!nextPath) {
    return "/login";
  }
  return `/login?next=${encodeURIComponent(safeNextPath(nextPath))}`;
}

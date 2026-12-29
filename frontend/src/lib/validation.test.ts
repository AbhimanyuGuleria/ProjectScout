import { describe, expect, it } from "vitest";

import {
  GOALS_MAX_LENGTH,
  isStrongEnoughPassword,
  isValidEmail,
  loginHref,
  normalizeEmail,
  PASSWORD_MIN_LENGTH,
  passwordChecks,
  passwordStrength,
  safeNextPath,
  validateTokenInput,
} from "@/lib/validation";

describe("email helpers", () => {
  it("normalizes by trimming and lowercasing", () => {
    expect(normalizeEmail("  Ada@Example.COM ")).toBe("ada@example.com");
  });

  it("accepts ordinary addresses and rejects malformed ones", () => {
    expect(isValidEmail("ada@example.com")).toBe(true);
    expect(isValidEmail("  ada@example.com ")).toBe(true);
    expect(isValidEmail("ada@example")).toBe(false);
    expect(isValidEmail("ada example@test.com")).toBe(false);
    expect(isValidEmail("@example.com")).toBe(false);
    expect(isValidEmail("")).toBe(false);
  });
});

describe("password helpers", () => {
  it("requires length within bounds and non-whitespace", () => {
    expect(isStrongEnoughPassword("")).toBe(false);
    expect(isStrongEnoughPassword(" ".repeat(PASSWORD_MIN_LENGTH))).toBe(false);
    expect(isStrongEnoughPassword("short")).toBe(false);
    expect(isStrongEnoughPassword("a".repeat(PASSWORD_MIN_LENGTH))).toBe(true);
    expect(isStrongEnoughPassword("a".repeat(129))).toBe(false);
  });

  it("treats variety as an optional hint, not a hard requirement", () => {
    const checks = passwordChecks("alllowercaseletters");
    const variety = checks.find((check) => check.id === "variety");
    expect(variety?.required).toBe(false);
    expect(variety?.passed).toBe(false);
    expect(isStrongEnoughPassword("alllowercaseletters")).toBe(true);
    expect(checks.find((check) => check.id === "length")?.passed).toBe(true);
  });

  it("reports strength tiers", () => {
    expect(passwordStrength("")).toBe("empty");
    expect(passwordStrength("too-short")).toBe("weak");
    expect(passwordStrength("alllowercaseletters")).toBe("fair");
    expect(passwordStrength("CorrectHorse9!")).toBe("fair");
    expect(passwordStrength("Correct-Horse-Battery9!")).toBe("strong");
  });
});

describe("validateTokenInput", () => {
  it("rejects empty, too short, and too long tokens", () => {
    expect(validateTokenInput("   ")).toMatch(/Paste the token/);
    expect(validateTokenInput("abc")).toMatch(/between 20 and 512/);
    expect(validateTokenInput("x".repeat(513))).toMatch(/between 20 and 512/);
  });

  it("accepts tokens within bounds after trimming", () => {
    expect(validateTokenInput(`  ${"x".repeat(20)}  `)).toBeNull();
    expect(validateTokenInput("x".repeat(512))).toBeNull();
  });
});

describe("safeNextPath", () => {
  it("falls back to the workspace for missing or unsafe targets", () => {
    expect(safeNextPath(null)).toBe("/workspace");
    expect(safeNextPath(undefined)).toBe("/workspace");
    expect(safeNextPath("")).toBe("/workspace");
    expect(safeNextPath("https://evil.example/workspace")).toBe("/workspace");
    expect(safeNextPath("//evil.example/workspace")).toBe("/workspace");
    expect(safeNextPath("/\\evil.example")).toBe("/workspace");
    expect(safeNextPath("workspace/profile")).toBe("/workspace");
  });

  it("does not bounce back to auth pages", () => {
    expect(safeNextPath("/login")).toBe("/workspace");
    expect(safeNextPath("/login?next=/workspace")).toBe("/workspace");
    expect(safeNextPath("/register")).toBe("/workspace");
    expect(safeNextPath("/register?next=%2Fworkspace")).toBe("/workspace");
  });

  it("preserves safe in-app destinations including query and hash", () => {
    expect(safeNextPath("/workspace/profile")).toBe("/workspace/profile");
    expect(safeNextPath("/workspace/profile#section-skills")).toBe(
      "/workspace/profile#section-skills",
    );
    expect(safeNextPath("/verify-email?token=abc")).toBe(
      "/verify-email?token=abc",
    );
  });
});

describe("loginHref", () => {
  it("returns a bare login path without a next target", () => {
    expect(loginHref()).toBe("/login");
    expect(loginHref(null)).toBe("/login");
    expect(loginHref("")).toBe("/login");
  });

  it("encodes a sanitized next target", () => {
    expect(loginHref("/workspace/profile#section-skills")).toBe(
      "/login?next=%2Fworkspace%2Fprofile%23section-skills",
    );
    expect(loginHref("https://evil.example")).toBe(
      "/login?next=%2Fworkspace",
    );
  });
});

describe("shared limits", () => {
  it("matches the backend contract", () => {
    expect(PASSWORD_MIN_LENGTH).toBe(12);
    expect(GOALS_MAX_LENGTH).toBe(1000);
  });
});

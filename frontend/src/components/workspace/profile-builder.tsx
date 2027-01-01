"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";

import { useToast } from "@/components/providers/toast-provider";
import { buttonClasses } from "@/components/ui/button";
import { ErrorPanel } from "@/components/ui/state-panel";
import { AccountUsernameSection } from "@/components/workspace/account-username-section";
import { BasicsSection } from "@/components/workspace/basics-section";
import { CompletenessSidebar } from "@/components/workspace/completeness-sidebar";
import { DomainsSection } from "@/components/workspace/domains-section";
import {
  NO_PROFILE_ERRORS,
  type ProfileFormErrors,
} from "@/components/workspace/profile-ui";
import { SkillsSection } from "@/components/workspace/skills-section";
import {
  api,
  describeError,
  fieldError,
  fieldErrorAt,
  isApiError,
} from "@/lib/api";
import {
  domainSelectionKey,
  draftFromProfile,
  draftKey,
  emptyProfileDraft,
  profileCompleteness,
  profileUpdateFromDraft,
  skillSelectionsKey,
  type ProfileDraft,
} from "@/lib/profile";
import type {
  ProfileOverview,
  SkillProficiency,
  SkillSelection,
} from "@/lib/types";
import { useTaxonomy } from "@/lib/use-taxonomy";
import {
  GOALS_MAX_LENGTH,
  MAX_DOMAINS,
  MAX_SKILLS,
  WEEKLY_HOURS_MAX,
  WEEKLY_HOURS_MIN,
} from "@/lib/validation";

type SectionKey = "profile" | "skills" | "domains";

function ProfileSkeleton() {
  return (
    <div
      className="space-y-6"
      role="status"
      aria-label="Loading academic profile"
    >
      <div className="space-y-3">
        <div className="skeleton h-3 w-28" />
        <div className="skeleton h-9 w-72 max-w-full" />
        <div className="skeleton h-4 w-full max-w-xl" />
      </div>
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_19rem]">
        <div className="space-y-6">
          {[0, 1, 2].map((section) => (
            <div key={section} className="glass-panel rounded-3xl p-6">
              <div className="flex items-center gap-3">
                <div className="skeleton size-10 rounded-2xl" />
                <div className="space-y-2">
                  <div className="skeleton h-4 w-48" />
                  <div className="skeleton h-3 w-72 max-w-full" />
                </div>
              </div>
              <div className="mt-6 grid gap-4 sm:grid-cols-2">
                {[0, 1, 2, 3, 4, 5].map((field) => (
                  <div key={field} className="skeleton h-16 rounded-xl" />
                ))}
              </div>
            </div>
          ))}
        </div>
        <div className="glass-panel hidden space-y-4 rounded-3xl p-5 xl:block">
          <div className="skeleton h-3 w-24" />
          <div className="mx-auto skeleton size-32 rounded-full" />
          <div className="skeleton h-4 w-full" />
          <div className="skeleton h-16 w-full rounded-2xl" />
          <div className="skeleton h-40 w-full rounded-2xl" />
        </div>
      </div>
      <span className="sr-only">Loading your profile and options…</span>
    </div>
  );
}

function PageHeader() {
  return (
    <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
      <div>
        <p className="eyebrow text-signal-300">Your profile</p>
        <h1 className="balance mt-3 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-[2.15rem]">
          Tell us about yourself
        </h1>
        <p className="pretty mt-2 max-w-2xl text-sm leading-6 text-slate-400">
          Three sections — your course and goals, your skills, and the topics
          you like. Save each section separately; nothing changes until you
          press save.
        </p>
      </div>
      <Link
        href="/workspace"
        className={buttonClasses({
          variant: "secondary",
          size: "md",
          className: "self-start lg:self-auto",
        })}
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        Back to overview
      </Link>
    </div>
  );
}

export function ProfileBuilder() {
  const taxonomy = useTaxonomy();
  const { toast } = useToast();

  const [overview, setOverview] = useState<ProfileOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const [draft, setDraft] = useState<ProfileDraft>(() => emptyProfileDraft());
  const [savedDraftKey, setSavedDraftKey] = useState<string>(() =>
    draftKey(emptyProfileDraft()),
  );
  const [selections, setSelections] = useState<SkillSelection[]>([]);
  const [savedSkillsKey, setSavedSkillsKey] = useState<string>(() =>
    skillSelectionsKey([]),
  );
  const [domainIds, setDomainIds] = useState<string[]>([]);
  const [savedDomainsKey, setSavedDomainsKey] = useState<string>(() =>
    domainSelectionKey([]),
  );

  const [profileErrors, setProfileErrors] =
    useState<ProfileFormErrors>(NO_PROFILE_ERRORS);
  const [skillsError, setSkillsError] = useState<string | null>(null);
  const [domainsError, setDomainsError] = useState<string | null>(null);
  const [savingSection, setSavingSection] = useState<SectionKey | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    api.profile
      .get(controller.signal)
      .then((next) => {
        if (controller.signal.aborted) {
          return;
        }
        setOverview(next);

        const nextDraft = draftFromProfile(next.profile);
        setDraft(nextDraft);
        setSavedDraftKey(draftKey(nextDraft));

        const nextSelections = next.skills.map((item) => ({
          skill_id: item.skill_id,
          proficiency: item.proficiency,
        }));
        setSelections(nextSelections);
        setSavedSkillsKey(skillSelectionsKey(nextSelections));

        const nextDomainIds = next.domains.map((item) => item.id);
        setDomainIds(nextDomainIds);
        setSavedDomainsKey(domainSelectionKey(nextDomainIds));

        setProfileErrors(NO_PROFILE_ERRORS);
        setSkillsError(null);
        setDomainsError(null);
        setLoading(false);
      })
      .catch((caught: unknown) => {
        if (controller.signal.aborted) {
          return;
        }
        if (caught instanceof DOMException && caught.name === "AbortError") {
          return;
        }
        setLoadError(describeError(caught));
        setLoading(false);
      });

    return () => controller.abort();
  }, [reloadKey]);

  const profileDirty = draftKey(draft) !== savedDraftKey;
  const skillsDirty = skillSelectionsKey(selections) !== savedSkillsKey;
  const domainsDirty = domainSelectionKey(domainIds) !== savedDomainsKey;
  const dirtySectionCount =
    Number(profileDirty) + Number(skillsDirty) + Number(domainsDirty);
  const anyDirty = dirtySectionCount > 0;

  const ready =
    !loading &&
    loadError === null &&
    overview !== null &&
    taxonomy.status === "ready";

  // Warn before leaving the tab/app with unsaved section edits.
  useEffect(() => {
    if (!anyDirty) {
      return;
    }
    function handleBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = "";
    }
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [anyDirty]);

  // Deep links from the overview (#section-skills, etc.) arrive before data loads.
  useEffect(() => {
    if (!ready) {
      return;
    }
    const rawHash = window.location.hash;
    if (!rawHash || rawHash.length < 2) {
      return;
    }
    let id: string;
    try {
      id = decodeURIComponent(rawHash.slice(1));
    } catch {
      return;
    }
    const frame = window.requestAnimationFrame(() => {
      document.getElementById(id)?.scrollIntoView({
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "auto"
          : "smooth",
        block: "start",
      });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [ready]);

  function handleDraftChange(
    next: ProfileDraft,
    cleared: (keyof ProfileDraft)[],
  ) {
    setDraft(next);
    setProfileErrors((current) => {
      const hasClearedField = cleared.some(
        (key) => key in current.fields,
      );
      if (current.form === null && !hasClearedField) {
        return current;
      }
      const fields = { ...current.fields };
      for (const key of cleared) {
        delete fields[key];
      }
      return { fields, form: null };
    });
  }

  function resetProfile() {
    setDraft(draftFromProfile(overview?.profile ?? null));
    setProfileErrors(NO_PROFILE_ERRORS);
  }

  function handleToggleSkill(skillId: string) {
    setSkillsError(null);
    setSelections((current) => {
      if (current.some((item) => item.skill_id === skillId)) {
        return current.filter((item) => item.skill_id !== skillId);
      }
      if (current.length >= MAX_SKILLS) {
        return current;
      }
      return [
        ...current,
        { skill_id: skillId, proficiency: "intermediate" as SkillProficiency },
      ];
    });
  }

  function handleChangeProficiency(
    skillId: string,
    proficiency: SkillProficiency,
  ) {
    setSkillsError(null);
    setSelections((current) =>
      current.map((item) =>
        item.skill_id === skillId ? { ...item, proficiency } : item,
      ),
    );
  }

  function resetSkills() {
    setSelections(
      (overview?.skills ?? []).map((item) => ({
        skill_id: item.skill_id,
        proficiency: item.proficiency,
      })),
    );
    setSkillsError(null);
  }

  function handleToggleDomain(domainId: string) {
    setDomainsError(null);
    setDomainIds((current) => {
      if (current.includes(domainId)) {
        return current.filter((id) => id !== domainId);
      }
      if (current.length >= MAX_DOMAINS) {
        return current;
      }
      return [...current, domainId];
    });
  }

  function resetDomains() {
    setDomainIds((overview?.domains ?? []).map((item) => item.id));
    setDomainsError(null);
  }

  async function saveProfile() {
    if (savingSection) {
      return;
    }
    const fields: Partial<Record<keyof ProfileDraft, string>> = {};

    if (draft.weekly_hours !== "") {
      const hours = Number(draft.weekly_hours);
      if (
        !Number.isInteger(hours) ||
        hours < WEEKLY_HOURS_MIN ||
        hours > WEEKLY_HOURS_MAX
      ) {
        fields.weekly_hours = `Enter a whole number between ${WEEKLY_HOURS_MIN} and ${WEEKLY_HOURS_MAX}.`;
      }
    }
    if (draft.learning_goals.length > GOALS_MAX_LENGTH) {
      fields.learning_goals = `Keep learning goals to ${GOALS_MAX_LENGTH} characters or fewer.`;
    }
    if (draft.specialization_id) {
      const branch =
        taxonomy.data?.branches.find(
          (item) => item.id === draft.academic_branch_id,
        ) ?? null;
      if (!branch) {
        fields.specialization_id =
          "Select an academic branch before selecting a specialization.";
      } else if (
        !branch.specializations.some(
          (item) => item.id === draft.specialization_id,
        )
      ) {
        fields.specialization_id =
          "Specialization does not belong to the selected academic branch.";
      }
    }

    if (Object.keys(fields).length > 0) {
      setProfileErrors({ fields, form: null });
      return;
    }

    setSavingSection("profile");
    setProfileErrors(NO_PROFILE_ERRORS);
    try {
      const next = await api.profile.update(profileUpdateFromDraft(draft));
      setOverview(next);
      const nextDraft = draftFromProfile(next.profile);
      setDraft(nextDraft);
      setSavedDraftKey(draftKey(nextDraft));
      toast({
        tone: "success",
        title: "Profile saved",
        description: "Your academic foundation and goals are up to date.",
      });
    } catch (caught) {
      if (isApiError(caught) && caught.status === 422) {
        const nextFields: Partial<Record<keyof ProfileDraft, string>> = {};
        for (const key of Object.keys(draft) as (keyof ProfileDraft)[]) {
          const message = fieldError(caught, key);
          if (message) {
            nextFields[key] = message;
          }
        }
        setProfileErrors({
          fields: nextFields,
          form:
            Object.keys(nextFields).length === 0
              ? describeError(caught)
              : "Some profile fields need attention. Review the highlighted inputs.",
        });
      } else {
        setProfileErrors({ fields: {}, form: describeError(caught) });
      }
    } finally {
      setSavingSection(null);
    }
  }

  async function saveSkills() {
    if (savingSection) {
      return;
    }
    if (selections.length > MAX_SKILLS) {
      setSkillsError(`Select at most ${MAX_SKILLS} skills.`);
      return;
    }
    setSavingSection("skills");
    setSkillsError(null);
    try {
      const response = await api.profile.replaceSkills(
        selections.map((item) => ({
          skill_id: item.skill_id,
          proficiency: item.proficiency,
        })),
      );
      setOverview((current) =>
        current ? { ...current, skills: response.skills } : current,
      );
      const nextSelections = response.skills.map((item) => ({
        skill_id: item.skill_id,
        proficiency: item.proficiency,
      }));
      setSelections(nextSelections);
      setSavedSkillsKey(skillSelectionsKey(nextSelections));
      toast({
        tone: "success",
        title: "Skills saved",
        description: `${response.skills.length} ${
          response.skills.length === 1 ? "skill" : "skills"
        } saved to your profile.`,
      });
    } catch (caught) {
      setSkillsError(fieldErrorAt(caught, "skills") ?? describeError(caught));
    } finally {
      setSavingSection(null);
    }
  }

  async function saveDomains() {
    if (savingSection) {
      return;
    }
    if (domainIds.length > MAX_DOMAINS) {
      setDomainsError(`Select at most ${MAX_DOMAINS} topics.`);
      return;
    }
    setSavingSection("domains");
    setDomainsError(null);
    try {
      const response = await api.profile.replaceDomains(domainIds);
      setOverview((current) =>
        current ? { ...current, domains: response.domains } : current,
      );
      const nextDomainIds = response.domains.map((item) => item.id);
      setDomainIds(nextDomainIds);
      setSavedDomainsKey(domainSelectionKey(nextDomainIds));
      toast({
        tone: "success",
        title: "Topics saved",
        description: `${response.domains.length} ${
          response.domains.length === 1 ? "topic" : "topics"
        } saved to your profile.`,
      });
    } catch (caught) {
      setDomainsError(
        fieldErrorAt(caught, "domain_ids") ?? describeError(caught),
      );
    } finally {
      setSavingSection(null);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <PageHeader />
        <ProfileSkeleton />
      </div>
    );
  }

  if (loadError || !overview) {
    return (
      <div className="space-y-6">
        <PageHeader />
        <div className="glass-panel rounded-3xl p-6">
          <ErrorPanel
            title="Could not load your profile"
            message={
              loadError ??
              "The profile response was empty. Try loading it again."
            }
            onRetry={() => {
              setLoading(true);
              setLoadError(null);
              setReloadKey((value) => value + 1);
            }}
          />
        </div>
      </div>
    );
  }

  if (taxonomy.status === "error") {
    return (
      <div className="space-y-6">
        <PageHeader />
        <div className="glass-panel rounded-3xl p-6">
          <ErrorPanel
            title="Profile options couldn't load"
            message="We couldn't load the lists of branches, skills, and topics for the profile form. Please try again in a moment."
            onRetry={taxonomy.retry}
            retryLabel="Try again"
          />
        </div>
      </div>
    );
  }

  if (taxonomy.status !== "ready") {
    return (
      <div className="space-y-6">
        <PageHeader />
        <ProfileSkeleton />
      </div>
    );
  }

  const taxonomyData = taxonomy.data;
  const completeness = profileCompleteness(overview);
  const selectedBranch =
    taxonomyData.branches.find(
      (branch) => branch.id === draft.academic_branch_id,
    ) ?? null;

  return (
    <div className="space-y-6">
      <PageHeader />

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_19rem]">
        <div className="min-w-0 space-y-6">
          <AccountUsernameSection />

          <BasicsSection
            taxonomy={taxonomyData}
            draft={draft}
            dirty={profileDirty}
            saving={savingSection === "profile"}
            errors={profileErrors}
            onDraftChange={handleDraftChange}
            onSave={() => void saveProfile()}
            onReset={resetProfile}
          />

          <SkillsSection
            catalog={taxonomyData.skills}
            savedSkills={overview.skills}
            selections={selections}
            dirty={skillsDirty}
            saving={savingSection === "skills"}
            error={skillsError}
            onToggle={handleToggleSkill}
            onChangeProficiency={handleChangeProficiency}
            onReset={resetSkills}
            onSave={() => void saveSkills()}
          />

          <DomainsSection
            domains={taxonomyData.domains}
            selectedIds={domainIds}
            branch={selectedBranch}
            dirty={domainsDirty}
            saving={savingSection === "domains"}
            error={domainsError}
            onToggle={handleToggleDomain}
            onReset={resetDomains}
            onSave={() => void saveDomains()}
          />
        </div>

        <CompletenessSidebar
          completeness={completeness}
          dirtySectionCount={dirtySectionCount}
          updatedAt={overview.profile?.updated_at ?? null}
        />
      </div>
    </div>
  );
}

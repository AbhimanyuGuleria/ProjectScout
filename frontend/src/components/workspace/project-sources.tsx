import {
  BookOpenText,
  Database,
  ExternalLink,
  FolderGit2,
} from "lucide-react";

import { formatDateTime } from "@/lib/labels";
import {
  groupProjectSources,
  type GroupedSourceLink,
} from "@/lib/search";
import type { SearchSource } from "@/lib/types";

const GROUP_META = [
  {
    key: "papers" as const,
    title: "Research papers",
    icon: BookOpenText,
  },
  {
    key: "datasets" as const,
    title: "Datasets",
    icon: Database,
  },
  {
    key: "projectLinks" as const,
    title: "Project links",
    icon: FolderGit2,
  },
];

function SourceLinkRow({ link }: { link: GroupedSourceLink }) {
  const content = (
    <>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[13px] font-medium text-slate-100">
          {link.title}
        </span>
        <span className="mt-0.5 block text-[11px] text-slate-500">
          {link.sourceLabel}
          {link.updatedAt ? ` · updated ${formatDateTime(link.updatedAt)}` : ""}
        </span>
      </span>
      {link.url ? (
        <ExternalLink
          aria-hidden="true"
          className="mt-0.5 size-3.5 shrink-0 text-slate-500 transition group-hover/link:text-signal-200"
        />
      ) : null}
    </>
  );

  if (!link.url) {
    return (
      <li className="flex items-start gap-3 rounded-xl border border-white/[0.07] bg-white/[0.025] px-3.5 py-2.5">
        {content}
      </li>
    );
  }

  return (
    <li>
      <a
        href={link.url}
        target="_blank"
        rel="noopener noreferrer nofollow"
        className="group/link flex items-start gap-3 rounded-xl border border-white/[0.07] bg-white/[0.025] px-3.5 py-2.5 transition hover:border-signal-300/35 hover:bg-signal-300/[0.06]"
      >
        {content}
        <span className="sr-only">(opens in a new tab)</span>
      </a>
    </li>
  );
}

export function ProjectSourceLinks({
  sources,
}: {
  sources: readonly SearchSource[];
}) {
  const grouped = groupProjectSources(sources);
  const hasAny = GROUP_META.some((group) => grouped[group.key].length > 0);

  if (!hasAny) {
    return (
      <p className="text-xs leading-5 text-slate-500">
        No source links are stored for this project yet.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      {GROUP_META.map((group) => {
        const links = grouped[group.key];
        if (links.length === 0) {
          return null;
        }
        const Icon = group.icon;
        return (
          <div key={group.key}>
            <p className="flex items-center gap-1.5 text-[11px] font-medium tracking-wide text-slate-400 uppercase">
              <Icon aria-hidden="true" className="size-3.5 text-signal-300" />
              {group.title}
            </p>
            <ul className="mt-2 space-y-2">
              {links.map((link) => (
                <SourceLinkRow key={link.id} link={link} />
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}

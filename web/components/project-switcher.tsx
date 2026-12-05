"use client";

import { useState, useTransition } from "react";
import { usePathname, useRouter } from "next/navigation";

import { selectProjectAction } from "@/app/actions";
import { projectSwitchTarget } from "@/lib/project-switch";

export function ProjectSwitcher({
  projects,
  activeId,
}: {
  projects: { id: string; name: string }[];
  activeId: string;
}) {
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const pathname = usePathname();
  const router = useRouter();

  if (projects.length < 2) {
    return (
      <span className="font-mono text-xs text-muted-foreground">{projects[0]?.name}</span>
    );
  }

  return (
    <div className="flex items-center gap-2">
      <select
        aria-label="Active project"
        value={activeId}
        disabled={pending}
        onChange={(event) => {
          const id = event.target.value;
          setError(null);
          startTransition(async () => {
            const result = await selectProjectAction(id);
            if (!result.ok) {
              setError(result.message);
              return;
            }
            const target = projectSwitchTarget(pathname, id);
            if (target) {
              router.push(target);
            } else {
              router.refresh();
            }
          });
        }}
        className="h-7 rounded-md border border-border bg-background px-2 font-mono text-xs text-foreground disabled:opacity-60"
      >
        {projects.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </select>
      {error && (
        <span role="alert" className="text-xs text-status-failure">
          {error}
        </span>
      )}
    </div>
  );
}

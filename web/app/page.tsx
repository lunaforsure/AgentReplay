import { cookies } from "next/headers";

import { AgentCard } from "@/components/agent-card";
import { AutoRefresh } from "@/components/auto-refresh";
import { CreateProjectForm } from "@/components/project-forms";
import { TimezoneSync } from "@/components/timezone-sync";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  TZ_COOKIE,
  TZ_NAME_COOKIE,
  buildHourGrid,
  currentHourStart,
  currentTimeMs,
  HOUR_MS,
  makeZone,
  offsetAt,
  parseOffset,
  parseTz,
} from "@/lib/activity";
import { getActivityHours } from "@/lib/api";
import { getViewerContext } from "@/lib/viewer";

export default async function HomePage() {
  const { email, projects } = await getViewerContext();
  const jar = await cookies();
  const offset = parseOffset(jar.get(TZ_COOKIE)?.value);
  const tz = parseTz(jar.get(TZ_NAME_COOKIE)?.value);
  const zone = makeZone(offset, tz);
  const nowMs = currentTimeMs();
  const endMs = currentHourStart(nowMs, zone) + HOUR_MS;
  const startMs = endMs - 24 * HOUR_MS;

  const cards = await Promise.all(
    projects.map(async (p) => {
      try {
        const data = await getActivityHours(
          { email, projectId: p.id },
          startMs,
          endMs,
          offsetAt(startMs, zone)
        );
        const last = data.buckets.length ? data.buckets[data.buckets.length - 1].hour_start : null;
        return { project: p, cells: buildHourGrid(data.buckets, startMs), lastActive: last, unavailable: false };
      } catch (err) {
        console.error("[home] activity failed for", p.id, err);
        return { project: p, cells: buildHourGrid([], startMs), lastActive: null, unavailable: true };
      }
    })
  );
  const waiting = cards.length > 0 && cards.every((c) => !c.lastActive && !c.unavailable);

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 px-6 py-10">
      <TimezoneSync current={offset} currentTz={tz} />
      {waiting && <AutoRefresh intervalMs={5000} />}
      <div>
        <h1 className="text-lg font-semibold">{projects.length === 0 ? "Register your first agent" : "Your agents"}</h1>
        <p className="text-sm text-muted-foreground">
          {projects.length === 0
            ? "Give your agent a name to get its API key. Its activity then shows up here, hour by hour."
            : "Open an agent to browse everything it did, one hour at a time."}
        </p>
      </div>

      {projects.length === 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Name your agent</CardTitle>
          </CardHeader>
          <CardContent>
            <CreateProjectForm firstProject />
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {cards.map((c) => (
              <AgentCard
                key={c.project.id}
                id={c.project.id}
                name={c.project.name}
                keyPrefix={c.project.api_key_prefix}
                cells={c.cells}
                lastActive={c.lastActive}
                unavailable={c.unavailable}
              />
            ))}
          </div>
          <details className="group rounded-xl ring-1 ring-foreground/10">
            <summary className="cursor-pointer select-none px-4 py-3 text-sm font-medium">Register another agent</summary>
            <div className="px-4 pb-4">
              <CreateProjectForm firstProject={false} />
            </div>
          </details>
        </>
      )}
    </main>
  );
}
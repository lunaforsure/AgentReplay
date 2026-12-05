import { AlertCircle, ArrowLeft, ChevronLeft, ChevronRight } from "lucide-react";
import { cookies } from "next/headers";
import Link from "next/link";
import { notFound } from "next/navigation";

import { RememberProject } from "@/components/remember-project";
import { SpanTypeBadge } from "@/components/span-type-badge";
import { StatusBadge } from "@/components/status-badge";
import { TimezoneSync } from "@/components/timezone-sync";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  HOUR_MS,
  TZ_COOKIE,
  TZ_NAME_COOKIE,
  currentTimeMs,
  dayKey,
  hourLabel,
  hourRangeLabel,
  makeZone,
  offsetAt,
  offsetLabel,
  parseOffset,
  parseStartMs,
  parseTz,
} from "@/lib/activity";
import { type SpanType, getActivityWindow } from "@/lib/api";
import { formatDuration } from "@/lib/format";
import { getViewerContext } from "@/lib/viewer";

export default async function AgentHourPage({
  params,
  searchParams,
}: {
  params: Promise<{ projectId: string }>;
  searchParams: Promise<{ start?: string }>;
}) {
  const { projectId } = await params;
  const { start } = await searchParams;
  const startMs = parseStartMs(start);
  if (startMs === null) notFound();

  const { email, projects, active } = await getViewerContext();
  const project = projects.find((p) => p.id === projectId);
  if (!project) notFound();

  const jar = await cookies();
  const offset = parseOffset(jar.get(TZ_COOKIE)?.value);
  const tz = parseTz(jar.get(TZ_NAME_COOKIE)?.value);
  const zone = makeZone(offset, tz);
  const data = await getActivityWindow({ email, projectId }, startMs, startMs + HOUR_MS);
  const nowMs = currentTimeMs();
  const maxMinute = Math.max(1, ...data.per_minute);
  const back = `/dashboard/${projectId}?day=${dayKey(startMs, zone)}`;
  const hourHref = (ms: number) => `/dashboard/${projectId}/hour?start=${ms}`;
  // The offset in force during this particular hour (differs across a DST change).
  const zoneLabel = tz ? `${tz}, ${offsetLabel(offsetAt(startMs, zone))}` : offsetLabel(offset);

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-4 px-6 py-10">
      <TimezoneSync current={offset} currentTz={tz} />
      {active?.id !== projectId && <RememberProject projectId={projectId} />}

      <div>
        <Link href={back} className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="size-3.5" />
          {project.name} · all hours
        </Link>
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold">{hourRangeLabel(startMs, zone)}</h1>
          <p className="text-sm text-muted-foreground">
            {project.name} · {zoneLabel}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link href={hourHref(startMs - HOUR_MS)} aria-label="Previous hour" className="rounded-md border border-border p-1.5 text-muted-foreground hover:text-foreground">
            <ChevronLeft className="size-4" />
          </Link>
          {startMs + HOUR_MS <= nowMs ? (
            <Link href={hourHref(startMs + HOUR_MS)} aria-label="Next hour" className="rounded-md border border-border p-1.5 text-muted-foreground hover:text-foreground">
              <ChevronRight className="size-4" />
            </Link>
          ) : (
            <span className="rounded-md border border-border p-1.5 text-muted-foreground/40">
              <ChevronRight className="size-4" />
            </span>
          )}
        </div>
      </div>

      {data.spans === 0 ? (
        <div className="rounded-md border border-dashed border-border px-6 py-14 text-center text-sm text-muted-foreground">
          Nothing was recorded in this hour.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {[
              ["Spans", data.spans],
              ["LLM calls", data.llm_calls],
              ["Tool calls", data.tool_calls],
              ["Errors", data.error_spans],
              ["Runs", data.runs.length],
            ].map(([label, value]) => (
              <Card size="sm" key={label}>
                <CardContent className="flex flex-col gap-1">
                  <span className={`font-mono text-2xl font-semibold ${label === "Errors" && value ? "text-status-failure" : ""}`}>{value}</span>
                  <span className="text-xs text-muted-foreground">{label}</span>
                </CardContent>
              </Card>
            ))}
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Minute by minute</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-1.5">
              <div className="flex h-20 items-end gap-px">
                {data.per_minute.map((n, i) => (
                  <div
                    key={i}
                    title={`${hourLabel(startMs + i * 60_000, zone)} — ${n} spans`}
                    className={n ? "min-w-0 flex-1 rounded-t-sm bg-status-ok/80" : "h-px min-w-0 flex-1 bg-muted"}
                    style={n ? { height: `${Math.max((n / maxMinute) * 100, 6)}%` } : undefined}
                  />
                ))}
              </div>
              <div className="flex justify-between font-mono text-[0.65rem] text-muted-foreground">
                <span>{hourLabel(startMs, zone)}</span>
                <span>{hourLabel(startMs + 30 * 60_000, zone)}</span>
                <span>{hourLabel(startMs + HOUR_MS, zone)}</span>
              </div>
            </CardContent>
          </Card>

          <div>
            <h2 className="mb-2 text-sm font-medium">Runs active this hour</h2>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Status</TableHead>
                  <TableHead>Run</TableHead>
                  <TableHead>Agent version</TableHead>
                  <TableHead className="text-right">Spans</TableHead>
                  <TableHead className="text-right">Errors</TableHead>
                  <TableHead>First → last</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.runs.map((r) => (
                  <TableRow key={r.run_id} className="hover:bg-muted/40">
                    <TableCell><StatusBadge status={r.status} /></TableCell>
                    <TableCell>
                      <Link href={`/runs/${r.run_id}`} title={r.run_id} className="font-mono text-sm underline-offset-4 hover:underline">
                        {r.run_id.slice(0, 8)}
                      </Link>
                    </TableCell>
                    <TableCell className="font-mono text-sm text-muted-foreground">{r.agent_version ?? "—"}</TableCell>
                    <TableCell className="text-right font-mono text-sm">{r.spans}</TableCell>
                    <TableCell className={`text-right font-mono text-sm ${r.error_spans ? "text-status-failure" : "text-muted-foreground"}`}>{r.error_spans}</TableCell>
                    <TableCell className="font-mono text-xs text-muted-foreground">
                      {hourLabel(new Date(r.first_at).getTime(), zone)}:{String(new Date(r.first_at).getUTCSeconds()).padStart(2, "0")} →{" "}
                      {hourLabel(new Date(r.last_at).getTime(), zone)}:{String(new Date(r.last_at).getUTCSeconds()).padStart(2, "0")}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <p className="mt-2 text-xs text-muted-foreground">
              A run opens its full span timeline and can be replayed or promoted to a regression test. Only this hour&apos;s
              spans are counted here.
            </p>
          </div>

          <div>
            <h2 className="mb-2 text-sm font-medium">What it called</h2>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Type</TableHead>
                  <TableHead>Name</TableHead>
                  <TableHead className="text-right">Calls</TableHead>
                  <TableHead className="text-right">Errors</TableHead>
                  <TableHead className="text-right">Avg</TableHead>
                  <TableHead className="text-right">Max</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.breakdown.map((b) => (
                  <TableRow key={`${b.type}:${b.name}`}>
                    <TableCell><SpanTypeBadge type={b.type as SpanType} /></TableCell>
                    <TableCell className="font-mono text-sm">{b.name}</TableCell>
                    <TableCell className="text-right font-mono text-sm">{b.count}</TableCell>
                    <TableCell className={`text-right font-mono text-sm ${b.errors ? "text-status-failure" : "text-muted-foreground"}`}>{b.errors}</TableCell>
                    <TableCell className="text-right font-mono text-sm text-muted-foreground">{formatDuration(b.avg_ms)}</TableCell>
                    <TableCell className="text-right font-mono text-sm text-muted-foreground">{formatDuration(b.max_ms)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          {data.errors.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <AlertCircle className="size-4 text-status-failure" />
                  Errors this hour
                </CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-2">
                {data.errors.map((e) => (
                  <Link
                    key={e.span_id}
                    href={`/runs/${e.run_id}`}
                    className="flex flex-wrap items-baseline gap-x-3 rounded-md border border-border px-3 py-2 text-xs hover:bg-muted/40"
                  >
                    <span className="font-mono text-muted-foreground">{hourLabel(new Date(e.at).getTime(), zone)}:{String(new Date(e.at).getUTCSeconds()).padStart(2, "0")}</span>
                    <span className="font-mono">{e.name}</span>
                    <span className="font-mono text-status-failure">{e.error.type ?? "Error"}</span>
                    <span className="min-w-0 flex-1 truncate text-muted-foreground">{e.error.message}</span>
                  </Link>
                ))}
              </CardContent>
            </Card>
          )}
          {data.truncated && (
            <p className="text-xs text-status-divergence">This hour has more than 50,000 spans; only the first 50,000 are summarised.</p>
          )}
        </>
      )}
    </main>
  );
}
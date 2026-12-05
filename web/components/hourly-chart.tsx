import Link from "next/link";

import { cn } from "@/lib/utils";
import { type HourCell, type Zone, hourLabel, hourRangeLabel } from "@/lib/activity";

/** One column per hour (23, 24 or 25 on a day); each non-empty hour links to that hour's own page. */
export function HourlyChart({
  cells,
  offsetMin,
  hrefFor,
  nowMs,
}: {
  cells: HourCell[];
  offsetMin: Zone;
  hrefFor: (startMs: number) => string;
  nowMs: number;
}) {
  const max = Math.max(1, ...cells.map((c) => c.spans));

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex h-40 items-end gap-1" role="list" aria-label="Spans per hour">
        {cells.map((c) => {
          const pct = (c.spans / max) * 100;
          const errPct = c.spans ? (c.errors / c.spans) * 100 : 0;
          const future = c.startMs > nowMs;
          const title = `${hourRangeLabel(c.startMs, offsetMin)} — ${c.spans} spans, ${c.llm} LLM, ${c.tool} tool, ${c.errors} errors`;
          const bar = (
            <div className="flex h-full w-full flex-col justify-end" title={title}>
              {c.spans > 0 ? (
                <div
                  className="flex w-full flex-col justify-end overflow-hidden rounded-t-sm bg-status-ok/70 transition-colors group-hover:bg-status-ok"
                  style={{ height: `${Math.max(pct, 4)}%` }}
                >
                  {c.errors > 0 && <div className="w-full bg-status-failure" style={{ height: `${errPct}%` }} />}
                </div>
              ) : (
                <div className={cn("h-0.5 w-full rounded-sm", future ? "bg-transparent" : "bg-muted")} />
              )}
            </div>
          );
          return (
            <div key={c.startMs} role="listitem" className="group h-full min-w-0 flex-1">
              {c.spans > 0 ? (
                <Link href={hrefFor(c.startMs)} className="block h-full" aria-label={title}>
                  {bar}
                </Link>
              ) : (
                bar
              )}
            </div>
          );
        })}
      </div>
      <div className="flex gap-1 font-mono text-[0.65rem] text-muted-foreground">
        {cells.map((c, i) => (
          <span key={c.startMs} className="min-w-0 flex-1 text-center">
            {i % 3 === 0 ? hourLabel(c.startMs, offsetMin).slice(0, 2) : ""}
          </span>
        ))}
      </div>
    </div>
  );
}
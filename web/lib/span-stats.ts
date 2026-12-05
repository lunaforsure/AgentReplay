import type { SpanOut, SpanType } from "./api";

export type DisplaySpanType = SpanType | (string & {});

export interface SpanTypeCount {
  type: DisplaySpanType;
  count: number;
}

export interface RunSpanStats {
  total: number;
  errorCount: number;
  typeCounts: SpanTypeCount[];
}

/**
 * Count total spans, error spans, and per-type breakdown in a single pass.
 * Counts every span type present rather than filtering to a fixed allowlist,
 * so the breakdown sum always equals `total`.
 */
export function computeRunStats(spans: readonly SpanOut[]): RunSpanStats {
  const counts = new Map<DisplaySpanType, number>();
  let errorCount = 0;

  for (const span of spans) {
    if (span.error != null) errorCount += 1;
    const type: DisplaySpanType =
      typeof span.type === "string" && span.type.trim().length > 0 ? span.type : "unknown";
    counts.set(type, (counts.get(type) ?? 0) + 1);
  }

  const typeCounts = Array.from(counts, ([type, count]) => ({ type, count })).sort(
    (a, b) => b.count - a.count || (a.type < b.type ? -1 : a.type > b.type ? 1 : 0)
  );

  return {
    total: spans.length,
    errorCount,
    typeCounts,
  };
}

/**
 * Hour/day arithmetic for the activity dashboard. Times are shifted into the
 * viewer's zone before reading calendar fields. A `Zone` is either a fixed
 * `offsetMin` (minutes east of UTC, from the `ar_tz` cookie) or an IANA zone
 * name (from the `ar_tzname` cookie) with that offset as a fallback. Named
 * zones are DST-aware, so days can have 23 or 25 hours.
 */

export const TZ_COOKIE = "ar_tz";
export const TZ_NAME_COOKIE = "ar_tzname";
export const HOUR_MS = 3_600_000;
export const DAY_MS = 24 * HOUR_MS;

export interface HourCell {
  startMs: number;
  spans: number;
  llm: number;
  tool: number;
  errors: number;
  runs: number;
}

export interface BucketLike {
  hour_start: string;
  spans: number;
  llm_calls: number;
  tool_calls: number;
  error_spans: number;
  runs: number;
}

/** A fixed offset (legacy), or an IANA zone name with a fallback offset. */
export type Zone = number | { tz: string; offsetMin: number };

export function parseOffset(value: string | undefined): number {
  const n = Number(value);
  return Number.isInteger(n) && n >= -840 && n <= 840 ? n : 0;
}

/** Valid IANA name (e.g. "America/New_York") or null. */
export function parseTz(value: string | undefined): string | null {
  if (!value) return null;
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: value });
    return value;
  } catch {
    return null;
  }
}

export function makeZone(offsetMin: number, tz: string | null): Zone {
  return tz ? { tz, offsetMin } : offsetMin;
}

const pad = (n: number) => String(n).padStart(2, "0");

const fmtCache = new Map<string, Intl.DateTimeFormat>();

/** Minutes east of UTC that apply at the instant `ms` in `zone` (DST-aware). */
export function offsetAt(ms: number, zone: Zone): number {
  if (typeof zone === "number") return zone;
  try {
    let f = fmtCache.get(zone.tz);
    if (!f) {
      f = new Intl.DateTimeFormat("en-US", {
        timeZone: zone.tz,
        hourCycle: "h23",
        year: "numeric",
        month: "numeric",
        day: "numeric",
        hour: "numeric",
        minute: "numeric",
        second: "numeric",
      });
      fmtCache.set(zone.tz, f);
    }
    const p: Record<string, number> = {};
    for (const part of f.formatToParts(new Date(ms))) {
      if (part.type !== "literal") p[part.type] = Number(part.value);
    }
    const asUtc = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second);
    return Math.round((asUtc - Math.floor(ms / 1000) * 1000) / 60_000);
  } catch {
    return zone.offsetMin;
  }
}

/** A Date whose UTC fields read as the local wall clock in `zone`. */
function wall(ms: number, zone: Zone): Date {
  return new Date(ms + offsetAt(ms, zone) * 60_000);
}

export function dayKey(ms: number, zone: Zone): string {
  const d = wall(ms, zone);
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
}

function addDays(key: string, n: number): string {
  const [y, m, d] = key.split("-").map(Number);
  const t = new Date(Date.UTC(y, m - 1, d + n));
  return `${t.getUTCFullYear()}-${pad(t.getUTCMonth() + 1)}-${pad(t.getUTCDate())}`;
}

/** UTC ms of the first instant of local day `key`, or null if malformed. */
export function dayStartMs(key: string | undefined, zone: Zone): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(key ?? "");
  if (!m) return null;
  const utc = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  // Binary search (in minutes) for the first instant whose local date is >= key.
  let lo = Math.floor((utc - 15 * HOUR_MS) / 60_000);
  let hi = Math.floor((utc + 15 * HOUR_MS) / 60_000);
  while (lo < hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (dayKey(mid * 60_000, zone) >= key!) hi = mid;
    else lo = mid + 1;
  }
  const start = lo * 60_000;
  return dayKey(start, zone) === key ? start : null;
}

export interface DayWindow {
  key: string;
  startMs: number;
  endMs: number;
  prev: string;
  next: string | null; // null when this is today (or later)
  isToday: boolean;
}

export function resolveDay(key: string | undefined, zone: Zone, nowMs: number): DayWindow {
  const today = dayKey(nowMs, zone);
  const start = dayStartMs(key, zone) ?? dayStartMs(today, zone)!;
  const k = dayKey(start, zone);
  const nextKey = addDays(k, 1);
  return {
    key: k,
    startMs: start,
    // 23h on spring-forward days, 25h on fall-back days
    endMs: dayStartMs(nextKey, zone) ?? start + DAY_MS,
    prev: addDays(k, -1),
    next: k >= today ? null : nextKey,
    isToday: k === today,
  };
}

/** Number of hour cells in a day window (23, 24 or 25). */
export function hoursInDay(day: DayWindow): number {
  return Math.round((day.endMs - day.startMs) / HOUR_MS);
}

/** Hour grid for [startMs, startMs + hours*1h), filling hours with no spans with zeros. */
export function buildHourGrid(buckets: BucketLike[], startMs: number, hours = 24): HourCell[] {
  const byStart = new Map<number, BucketLike>();
  for (const b of buckets) byStart.set(new Date(b.hour_start).getTime(), b);
  return Array.from({ length: hours }, (_, i) => {
    const s = startMs + i * HOUR_MS;
    const b = byStart.get(s);
    return {
      startMs: s,
      spans: b?.spans ?? 0,
      llm: b?.llm_calls ?? 0,
      tool: b?.tool_calls ?? 0,
      errors: b?.error_spans ?? 0,
      runs: b?.runs ?? 0,
    };
  });
}

export function totals(cells: HourCell[]) {
  return cells.reduce(
    (t, c) => ({
      spans: t.spans + c.spans,
      llm: t.llm + c.llm,
      tool: t.tool + c.tool,
      errors: t.errors + c.errors,
      activeHours: t.activeHours + (c.spans > 0 ? 1 : 0),
    }),
    { spans: 0, llm: 0, tool: 0, errors: 0, activeHours: 0 }
  );
}

/** "15:00" */
export function hourLabel(ms: number, zone: Zone): string {
  const d = wall(ms, zone);
  return `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
}

const DOW = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "Sat 7 Nov" */
export function dateLabel(ms: number, zone: Zone): string {
  const d = wall(ms, zone);
  return `${DOW[d.getUTCDay()]} ${d.getUTCDate()} ${MON[d.getUTCMonth()]}`;
}

/** "Sat 7 Nov, 15:00–16:00" */
export function hourRangeLabel(startMs: number, zone: Zone): string {
  return `${dateLabel(startMs, zone)}, ${hourLabel(startMs, zone)}–${hourLabel(startMs + HOUR_MS, zone)}`;
}

/** "UTC+05:30" */
export function offsetLabel(offsetMin: number): string {
  const sign = offsetMin < 0 ? "-" : "+";
  const abs = Math.abs(offsetMin);
  return `UTC${sign}${pad(Math.floor(abs / 60))}:${pad(abs % 60)}`;
}

/** Parse the `?start=` ms param of the hour page; null if not a plain integer. */
export function parseStartMs(value: string | undefined): number | null {
  if (!value || !/^\d{10,14}$/.test(value)) return null;
  return Number(value);
}

/** Start (UTC ms) of the local hour containing `nowMs`. */
export function currentHourStart(nowMs: number, zone: Zone): number {
  const off = offsetAt(nowMs, zone) * 60_000;
  return Math.floor((nowMs + off) / HOUR_MS) * HOUR_MS - off;
}

/** Wall clock for server components (kept out of render bodies for the react-hooks/purity lint). */
export function currentTimeMs(): number {
  return Date.now();
}
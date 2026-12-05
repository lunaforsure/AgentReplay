import assert from "node:assert/strict";
import test from "node:test";

import {
  HOUR_MS,
  buildHourGrid,
  dayKey,
  hourLabel,
  hourRangeLabel,
  hoursInDay,
  offsetLabel,
  parseOffset,
  parseStartMs,
  resolveDay,
  totals,
} from "../activity.ts";

const IST = 330;
// 2026-11-07T10:20:00Z = 15:50 IST
const NOW = Date.UTC(2026, 10, 7, 10, 20);

test("offset cookie is validated", () => {
  assert.equal(parseOffset("330"), 330);
  assert.equal(parseOffset("-300"), -300);
  assert.equal(parseOffset("abc"), 0);
  assert.equal(parseOffset("99999"), 0);
  assert.equal(parseOffset(undefined), 0);
});

test("day windows follow the local calendar, not UTC", () => {
  const d = resolveDay(undefined, IST, NOW);
  assert.equal(d.key, "2026-11-07");
  assert.equal(d.startMs, Date.UTC(2026, 10, 6, 18, 30)); // local midnight = 18:30Z the day before
  assert.equal(d.endMs - d.startMs, 24 * HOUR_MS);
  assert.equal(d.prev, "2026-11-06");
  assert.equal(d.next, null);
  assert.ok(d.isToday);

  const past = resolveDay("2026-11-05", IST, NOW);
  assert.equal(past.next, "2026-11-06");
  assert.ok(!past.isToday);
  // garbage falls back to today
  assert.equal(resolveDay("2026-13-99", IST, NOW).key, "2026-11-07");
  assert.equal(dayKey(NOW, 0), "2026-11-07");
});

test("hour grid fills the gaps and totals add up", () => {
  const day = resolveDay(undefined, IST, NOW);
  const nineAm = day.startMs + 9 * HOUR_MS;
  const grid = buildHourGrid(
    [
      { hour_start: new Date(nineAm).toISOString(), spans: 4, llm_calls: 3, tool_calls: 1, error_spans: 1, runs: 1 },
      { hour_start: new Date(nineAm + 2 * HOUR_MS).toISOString(), spans: 6, llm_calls: 2, tool_calls: 4, error_spans: 0, runs: 2 },
    ],
    day.startMs
  );
  assert.equal(grid.length, 24);
  assert.equal(grid[9].spans, 4);
  assert.equal(grid[10].spans, 0);
  assert.deepEqual(totals(grid), { spans: 10, llm: 5, tool: 5, errors: 1, activeHours: 2 });
});

test("labels", () => {
  const start = Date.UTC(2026, 10, 7, 9, 30); // 15:00 IST
  assert.equal(hourRangeLabel(start, IST), "Sat 7 Nov, 15:00–16:00");
  assert.equal(offsetLabel(IST), "UTC+05:30");
  assert.equal(offsetLabel(-300), "UTC-05:00");
  assert.equal(parseStartMs("1794043800000"), 1794043800000);
  assert.equal(parseStartMs("2026-11-07"), null);
});

// ---- Daylight-saving tests (issue #148) ----

const NY = { tz: "America/New_York", offsetMin: -300 };
const LON = { tz: "Europe/London", offsetMin: 0 };
const LATER = Date.UTC(2026, 11, 20); // a "today" after every date tested below

test("DST days have 23 or 25 hours, normal days 24", () => {
  assert.equal(hoursInDay(resolveDay("2026-03-08", NY, LATER)), 23); // US spring forward
  assert.equal(hoursInDay(resolveDay("2026-11-01", NY, LATER)), 25); // US fall back
  assert.equal(hoursInDay(resolveDay("2026-03-29", LON, LATER)), 23); // UK spring forward
  assert.equal(hoursInDay(resolveDay("2026-10-25", LON, LATER)), 25); // UK fall back
  assert.equal(hoursInDay(resolveDay("2026-06-15", NY, LATER)), 24); // ordinary day
  assert.equal(hoursInDay(resolveDay("2026-03-08", IST, LATER)), 24); // no DST in India
});

test("fall-back day shows the repeated hour twice, spring-forward skips one", () => {
  const fall = resolveDay("2026-11-01", NY, LATER);
  const fallGrid = buildHourGrid([], fall.startMs, hoursInDay(fall));
  const fallLabels = fallGrid.map((c) => hourLabel(c.startMs, NY));
  assert.equal(fallGrid.length, 25);
  assert.equal(fallLabels.filter((l) => l === "01:00").length, 2);
  // every cell is a distinct instant, so nothing is merged or duplicated
  assert.equal(new Set(fallGrid.map((c) => c.startMs)).size, 25);

  const spring = resolveDay("2026-03-08", NY, LATER);
  const springGrid = buildHourGrid([], spring.startMs, hoursInDay(spring));
  const springLabels = springGrid.map((c) => hourLabel(c.startMs, NY));
  assert.equal(springGrid.length, 23);
  assert.ok(!springLabels.includes("02:00"));
});

test("day keys stay correct across a DST change", () => {
  const spring = resolveDay("2026-03-08", NY, LATER);
  assert.equal(spring.prev, "2026-03-07");
  assert.equal(spring.next, "2026-03-09");
  assert.equal(dayKey(spring.endMs - 1, NY), "2026-03-08");
  assert.equal(dayKey(spring.endMs, NY), "2026-03-09");
});
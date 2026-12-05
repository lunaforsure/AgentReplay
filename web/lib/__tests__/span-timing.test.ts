import assert from "node:assert/strict";
import test from "node:test";

import type { SpanOut } from "../api.ts";
import { computeTimeBounds, timelinePosition } from "../span-timing.ts";

const BASE_MS = Date.UTC(2026, 10, 6, 9, 0, 0);
const iso = (offsetMs: number) => new Date(BASE_MS + offsetMs).toISOString();

function makeSpan(id: string, started_at: string, duration_ms: number): SpanOut {
  return {
    id,
    run_id: "r1",
    parent_id: null,
    type: "tool",
    name: id,
    input: {},
    output: null,
    error: null,
    started_at,
    duration_ms,
    fingerprint: null,
  };
}

test("initial zero-duration span gets minimum width at the start of the timeline", () => {
  const initial = makeSpan("init", iso(0), 0);
  const main = makeSpan("main", iso(0), 1000);
  const bounds = computeTimeBounds([initial, main]);

  const pos = timelinePosition(initial, bounds);
  assert.equal(pos.offsetPct, 0);
  assert.equal(pos.widthPct, 0.6);
  assert.ok(pos.offsetPct + pos.widthPct <= 100);
});

test("final zero-duration span stays inside the 0-100% timeline", () => {
  const main = makeSpan("main", iso(0), 1000);
  const final = makeSpan("final", iso(1000), 0);
  const bounds = computeTimeBounds([main, final]);

  const pos = timelinePosition(final, bounds);
  assert.equal(pos.offsetPct, 99.4);
  assert.equal(pos.widthPct, 0.6);
  assert.ok(pos.offsetPct >= 0);
  assert.ok(pos.offsetPct + pos.widthPct <= 100);
});

test("normal span preserves its exact offset and width", () => {
  const root = makeSpan("root", iso(0), 1000);
  const middle = makeSpan("middle", iso(250), 500);
  const bounds = computeTimeBounds([root, middle]);

  const pos = timelinePosition(middle, bounds);
  assert.equal(pos.offsetPct, 25);
  assert.equal(pos.widthPct, 50);
  assert.ok(pos.offsetPct + pos.widthPct <= 100);
});

test("spans at the right boundary never exceed 100% total width", () => {
  const root = makeSpan("root", iso(0), 1000);
  const tinyAtEnd = makeSpan("tiny-end", iso(998), 2);
  const normalAtEnd = makeSpan("normal-end", iso(800), 200);
  const bounds = computeTimeBounds([root, tinyAtEnd, normalAtEnd]);

  const tinyPos = timelinePosition(tinyAtEnd, bounds);
  assert.equal(tinyPos.offsetPct, 99.4);
  assert.equal(tinyPos.widthPct, 0.6);
  assert.ok(tinyPos.offsetPct + tinyPos.widthPct <= 100);

  const normalPos = timelinePosition(normalAtEnd, bounds);
  assert.equal(normalPos.offsetPct, 80);
  assert.equal(normalPos.widthPct, 20);
  assert.ok(normalPos.offsetPct + normalPos.widthPct <= 100);
});

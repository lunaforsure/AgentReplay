import assert from "node:assert/strict";
import test from "node:test";

import type { SpanOut } from "../api.ts";
import { computeRunStats } from "../span-stats.ts";

let nextId = 0;

function makeSpan(type: string, error: SpanOut["error"] = null): SpanOut {
  nextId += 1;
  return {
    id: `span-${nextId}`,
    run_id: "run-1",
    parent_id: null,
    type: type as SpanOut["type"],
    name: `${type}-op`,
    input: {},
    output: null,
    error,
    started_at: "2026-11-06T09:00:00Z",
    duration_ms: 10,
    fingerprint: null,
  };
}

function assertBreakdownMatchesTotal(spans: readonly SpanOut[]) {
  const stats = computeRunStats(spans);
  const sum = stats.typeCounts.reduce((acc, entry) => acc + entry.count, 0);
  const uniqueTypes = new Set(stats.typeCounts.map((entry) => entry.type));
  assert.equal(stats.total, spans.length);
  assert.equal(sum, stats.total);
  assert.equal(uniqueTypes.size, stats.typeCounts.length);
  return stats;
}

test("empty span list produces zero total, zero errors, and empty breakdown", () => {
  const stats = assertBreakdownMatchesTotal([]);
  assert.equal(stats.total, 0);
  assert.equal(stats.errorCount, 0);
  assert.deepEqual(stats.typeCounts, []);
});

test("run containing only node spans counts node spans accurately", () => {
  const spans = [makeSpan("node"), makeSpan("node"), makeSpan("node")];
  const stats = assertBreakdownMatchesTotal(spans);
  assert.equal(stats.errorCount, 0);
  assert.deepEqual(stats.typeCounts, [{ type: "node", count: 3 }]);
});

test("run containing the original span types counts each present type", () => {
  const spans = [
    makeSpan("node"),
    makeSpan("llm"),
    makeSpan("llm"),
    makeSpan("tool"),
    makeSpan("tool"),
    makeSpan("tool"),
    makeSpan("checkpoint"),
  ];
  const stats = assertBreakdownMatchesTotal(spans);
  assert.deepEqual(stats.typeCounts, [
    { type: "tool", count: 3 },
    { type: "llm", count: 2 },
    { type: "checkpoint", count: 1 },
    { type: "node", count: 1 },
  ]);
});

test("mixed run with node, llm, tool, checkpoint, policy, alert, and decision agrees with total", () => {
  const spans = [
    makeSpan("node"),
    makeSpan("llm"),
    makeSpan("llm"),
    makeSpan("policy"),
    makeSpan("tool"),
    makeSpan("tool"),
    makeSpan("tool"),
    makeSpan("decision"),
    makeSpan("checkpoint"),
    makeSpan("policy"),
    makeSpan("alert", { type: "ScopeViolation", message: "halted" }),
  ];
  const stats = assertBreakdownMatchesTotal(spans);
  assert.equal(stats.total, 11);
  assert.equal(stats.errorCount, 1);
  assert.deepEqual(Object.fromEntries(stats.typeCounts.map((c) => [c.type, c.count])), {
    node: 1,
    llm: 2,
    tool: 3,
    checkpoint: 1,
    policy: 2,
    decision: 1,
    alert: 1,
  });
});

test("run containing only control-plane spans includes every control-plane type", () => {
  const spans = [
    makeSpan("policy"),
    makeSpan("policy"),
    makeSpan("scope_violation", { type: "ScopeViolation", message: "blocked" }),
    makeSpan("alert"),
    makeSpan("decision"),
    makeSpan("decision"),
    makeSpan("message"),
    makeSpan("data_read"),
    makeSpan("negotiation"),
    makeSpan("screenshot"),
  ];
  const stats = assertBreakdownMatchesTotal(spans);
  assert.equal(stats.total, 10);
  assert.equal(stats.errorCount, 1);
  assert.deepEqual(Object.fromEntries(stats.typeCounts.map((c) => [c.type, c.count])), {
    policy: 2,
    scope_violation: 1,
    alert: 1,
    decision: 2,
    message: 1,
    data_read: 1,
    negotiation: 1,
    screenshot: 1,
  });
});

test("valid additional or newly introduced span types are counted without collision", () => {
  const spans = [
    makeSpan("node"),
    makeSpan("guardrail"),
    makeSpan("guardrail"),
    makeSpan("toString"),
  ];
  const stats = assertBreakdownMatchesTotal(spans);
  assert.deepEqual(stats.typeCounts, [
    { type: "guardrail", count: 2 },
    { type: "node", count: 1 },
    { type: "toString", count: 1 },
  ]);
});

test("missing, undefined, empty, and whitespace-only span types bucket under unknown", () => {
  const missingType = makeSpan("node");
  delete (missingType as Partial<SpanOut>).type;

  const undefinedType = makeSpan("node");
  (undefinedType as { type?: SpanOut["type"] }).type = undefined;

  const emptyType = makeSpan("");
  const whitespaceType = makeSpan("   ");

  for (const [label, span] of [
    ["missing", missingType],
    ["undefined", undefinedType],
    ["empty", emptyType],
    ["whitespace", whitespaceType],
  ] as const) {
    const stats = assertBreakdownMatchesTotal([span]);
    assert.deepEqual(stats.typeCounts, [{ type: "unknown", count: 1 }], `failed for ${label}`);
  }

  const combined = [missingType, undefinedType, emptyType, whitespaceType, makeSpan("node")];
  const combinedStats = assertBreakdownMatchesTotal(combined);
  assert.deepEqual(combinedStats.typeCounts, [
    { type: "unknown", count: 4 },
    { type: "node", count: 1 },
  ]);
});

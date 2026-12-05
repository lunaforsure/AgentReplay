import assert from "node:assert/strict";
import test from "node:test";

import { advance, filterValidBoxes, isValidSamBox, pressPlay, stepTo } from "../walkthrough.ts";

test("Replay returns to the first beat, keeps playing and advances", () => {
  const replayed = pressPlay({ index: 3, playing: false }, 3);
  assert.deepEqual(replayed, { index: 0, playing: true });
  assert.deepEqual(advance(replayed, 3), { index: 1, playing: true });
});

test("a one-beat walkthrough replays, then stops after the delay", () => {
  const replayed = pressPlay({ index: 0, playing: false }, 0);
  assert.deepEqual(replayed, { index: 0, playing: true });
  assert.deepEqual(advance(replayed, 0), { index: 0, playing: false });
});

test("Pause on the last beat pauses instead of restarting", () => {
  assert.deepEqual(pressPlay({ index: 3, playing: true }, 3), { index: 3, playing: false });
});

test("Play resumes from the current beat", () => {
  assert.deepEqual(pressPlay({ index: 2, playing: false }, 3), { index: 2, playing: true });
});

test("manual steps pause and stay in range", () => {
  assert.deepEqual(stepTo(2, 3), { index: 2, playing: false });
  assert.deepEqual(stepTo(-1, 3), { index: 0, playing: false });
  assert.deepEqual(stepTo(9, 3), { index: 3, playing: false });
});

test("SAM boxes reject invalid geometry and non-finite coordinates", () => {
  const invalid: unknown[] = [
    null,
    undefined,
    "not-a-box",
    [0, 0, 10, 10, 100, 100],
    { x1: 0, y1: 0, x2: 10, y2: 10, w: 100 }, // missing h
    { x1: "0", y1: 0, x2: 10, y2: 10, w: 100, h: 100 }, // string coordinate
    { x1: 0, y1: 0, x2: 10, y2: 10, w: 0, h: 100 }, // zero image width
    { x1: 0, y1: 0, x2: 10, y2: 10, w: 100, h: 0 }, // zero image height
    { x1: 10, y1: 10, x2: 10, y2: 20, w: 100, h: 100 }, // zero-width box
    { x1: 10, y1: 20, x2: 30, y2: 20, w: 100, h: 100 }, // zero-height box
    { x1: 30, y1: 10, x2: 10, y2: 20, w: 100, h: 100 }, // reversed x
    { x1: 10, y1: 40, x2: 30, y2: 20, w: 100, h: 100 }, // reversed y
    { x1: -1, y1: 10, x2: 30, y2: 20, w: 100, h: 100 }, // negative coordinate
    { x1: 10, y1: 10, x2: 30, y2: 20, w: -100, h: 100 }, // negative dimension
    { x1: 10, y1: 10, x2: 101, y2: 20, w: 100, h: 100 }, // x2 > w
    { x1: 10, y1: 10, x2: 30, y2: 101, w: 100, h: 100 }, // y2 > h
    { x1: Number.NaN, y1: 10, x2: 30, y2: 20, w: 100, h: 100 },
    { x1: 10, y1: 10, x2: Number.POSITIVE_INFINITY, y2: 20, w: 100, h: 100 },
    { x1: 10, y1: 10, x2: 30, y2: 20, w: Number.NEGATIVE_INFINITY, h: 100 },
  ];

  for (const box of invalid) {
    assert.equal(isValidSamBox(box), false);
  }
  assert.deepEqual(filterValidBoxes(invalid), []);
  assert.deepEqual(filterValidBoxes(undefined), []);
  assert.deepEqual(filterValidBoxes(null), []);
  assert.deepEqual(filterValidBoxes("not-an-array"), []);
  assert.deepEqual(filterValidBoxes({ x1: 0, y1: 0, x2: 10, y2: 10, w: 100, h: 100 }), []);
  assert.deepEqual(filterValidBoxes(123), []);
});

test("SAM box filtering preserves valid edge-touching boxes and ordering in mixed inputs", () => {
  const fullEdge = { x1: 0, y1: 0, x2: 900, y2: 560, w: 900, h: 560 };
  const cornerEdge = { x1: 899, y1: 559, x2: 900, y2: 560, w: 900, h: 560 };
  const mixed = [
    null,
    fullEdge,
    undefined,
    { x1: 10, y1: 10, x2: 20 }, // missing fields
    { x1: 10, y1: 10, x2: 10, y2: 20, w: 900, h: 560 },
    { x1: 20, y1: 10, x2: 10, y2: 20, w: 900, h: 560 },
    { x1: 10, y1: 10, x2: 901, y2: 20, w: 900, h: 560 },
    cornerEdge,
  ];

  assert.deepEqual(filterValidBoxes(mixed), [fullEdge, cornerEdge]);
});

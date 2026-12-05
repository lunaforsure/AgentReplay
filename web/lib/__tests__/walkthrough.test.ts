import assert from "node:assert/strict";
import test from "node:test";

import { advance, pressPlay, stepTo } from "../walkthrough.ts";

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

import type { BoxAnnotation } from "./control-plane";

export type PlaybackState = { index: number; playing: boolean };
export type SamBox = BoxAnnotation["boxes"][number];

export function isValidSamBox(box: unknown): box is SamBox {
  if (box === null || typeof box !== "object" || Array.isArray(box)) return false;
  const candidate = box as Record<string, unknown>;
  const x1 = candidate.x1;
  const y1 = candidate.y1;
  const x2 = candidate.x2;
  const y2 = candidate.y2;
  const w = candidate.w;
  const h = candidate.h;
  return (
    typeof x1 === "number" &&
    typeof y1 === "number" &&
    typeof x2 === "number" &&
    typeof y2 === "number" &&
    typeof w === "number" &&
    typeof h === "number" &&
    Number.isFinite(x1) &&
    Number.isFinite(y1) &&
    Number.isFinite(x2) &&
    Number.isFinite(y2) &&
    Number.isFinite(w) &&
    Number.isFinite(h) &&
    w > 0 &&
    h > 0 &&
    0 <= x1 &&
    x1 < x2 &&
    x2 <= w &&
    0 <= y1 &&
    y1 < y2 &&
    y2 <= h
  );
}

export function filterValidBoxes(boxes: unknown): SamBox[] {
  if (!Array.isArray(boxes)) return [];
  return boxes.filter(isValidSamBox);
}

export function pressPlay({ index, playing }: PlaybackState, last: number): PlaybackState {
  if (playing) return { index, playing: false };
  return { index: index >= last ? 0 : index, playing: true };
}

export function stepTo(next: number, last: number): PlaybackState {
  return { index: Math.min(Math.max(next, 0), last), playing: false };
}

export function advance({ index }: PlaybackState, last: number): PlaybackState {
  return index >= last ? { index, playing: false } : { index: index + 1, playing: true };
}

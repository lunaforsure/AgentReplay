export type PlaybackState = { index: number; playing: boolean };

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

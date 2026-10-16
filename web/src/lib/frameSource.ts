// FrameSource (VIEWER_BRIEF V9): where the Director gets its frames from, so a live mode can plug in later
// without rewriting the viewer.
//
//   ReplaySource (now)  — lib/replay.ts `Replay`: a whole recorded episode file, any frame at any time.
//   LiveSource (W4)     — will wrap the WebSocket of PROJECT.md §10.1: frames arrive one per sim-minute and are
//                         appended; `length` grows, `complete` stays false until the episode ends. It keeps the same
//                         cell-state / fire-timing arrays as Replay, so the scene components need no change.
// Not built now (no server work in this brief) — only the seam.

export interface FrameSource {
  /** Frames available right now (a live source grows; a replay is fixed). */
  readonly length: number;
  /** True when no more frames will arrive (always true for a replay). */
  readonly complete: boolean;
  /** Bring the cell state to frame `position` (fractional allowed). Returns true if anything changed. */
  seek(position: number): boolean;
}

// Replay engine: turns the sparse frame diffs of an episode into the full cell state at any frame.
//
// Frames only list the cells that changed (PROJECT.md §10.2). Playing forward we apply diffs one by
// one; to scrub backwards fast we keep a full copy of the state every KEYFRAME_EVERY frames and
// replay from the nearest one. Lives outside React state: the 3D scene reads it inside useFrame.

import { CELL_STATES, MAP_CELLS, type EpisodeFile, type EpisodeFrame } from "../contract";

const KEYFRAME_EVERY = 20;
export const STATE_CODE: Record<string, number> = Object.fromEntries(CELL_STATES.map((s, i) => [s, i]));

export class Replay {
  readonly frames: EpisodeFrame[];
  readonly startHour: number;
  readonly config: Record<string, unknown>; // episode header config (scenario, fleet, crew routing)
  readonly state = new Uint8Array(MAP_CELLS * MAP_CELLS); // current cell states
  /** Cells changed by the last seek (for incremental tree updates); null = everything changed. */
  changed: number[] | null = null;
  version = 0; // bumps whenever `state` changes
  /** Number of BURNING cells at each frame (for the side panel; independent of `state`). */
  readonly burningAt: Int32Array;
  private current = -1;
  private keyframes = new Map<number, Uint8Array>();
  private base: Uint8Array;

  constructor(episode: EpisodeFile, nonfuel: Uint8Array) {
    this.frames = episode.frames;
    this.startHour = episode.header.start_hour;
    this.config = episode.header.config ?? {};
    this.base = new Uint8Array(MAP_CELLS * MAP_CELLS);
    for (let i = 0; i < nonfuel.length; i++) this.base[i] = nonfuel[i] ? STATE_CODE.NONFUEL : STATE_CODE.UNBURNED;
    // Build keyframes once (cheap: ~360 frames × a few dozen diffs).
    const s = this.base.slice();
    this.burningAt = new Int32Array(this.frames.length);
    let burning = 0;
    this.frames.forEach((frame, i) => {
      for (const [idx, name] of frame.fire) {
        const code = STATE_CODE[name];
        burning += (code === STATE_CODE.BURNING ? 1 : 0) - (s[idx] === STATE_CODE.BURNING ? 1 : 0);
        s[idx] = code;
      }
      this.burningAt[i] = burning;
      if (i % KEYFRAME_EVERY === 0) this.keyframes.set(i, s.slice());
    });
    this.seek(0);
  }

  get length(): number {
    return this.frames.length;
  }

  /** Integer frame that `state` currently shows. */
  get frame(): number {
    return this.current;
  }

  /** Bring `state` to frame `index` (integer). Returns true if anything changed. */
  seek(index: number): boolean {
    const target = Math.max(0, Math.min(this.frames.length - 1, Math.floor(index)));
    if (target === this.current) return false;
    if (target === this.current + 1) {
      const diffs = this.frames[target].fire;
      for (const [idx, name] of diffs) this.state[idx] = STATE_CODE[name];
      this.changed = diffs.map(([idx]) => idx);
    } else {
      const key = target - (target % KEYFRAME_EVERY);
      this.state.set(this.keyframes.get(key)!);
      for (let i = key + 1; i <= target; i++) for (const [idx, name] of this.frames[i].fire) this.state[idx] = STATE_CODE[name];
      this.changed = null;
    }
    this.current = target;
    this.version++;
    return true;
  }

  /** Sim clock (hours, 0–24) at a fractional frame position. */
  hourAt(position: number): number {
    const i = Math.max(0, Math.min(this.frames.length - 1, Math.floor(position)));
    return (this.startHour + this.frames[i].t / 60 + (position - i) / 60) % 24;
  }
}

/** Linear interpolation of a unit's position between two frames (smooth motion between sim minutes). */
export function unitPosition(frames: EpisodeFrame[], unitIndex: number, position: number): { x: number; y: number } {
  const i = Math.max(0, Math.min(frames.length - 1, Math.floor(position)));
  const j = Math.min(frames.length - 1, i + 1);
  const a = frames[i].units[unitIndex];
  const b = frames[j].units[unitIndex];
  const f = position - i;
  return { x: a.x + (b.x - a.x) * f, y: a.y + (b.y - a.y) * f };
}

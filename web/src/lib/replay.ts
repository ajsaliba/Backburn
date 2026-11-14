// Replay engine: turns the sparse frame diffs of an episode into the full cell state at any frame.
//
// Frames only list the cells that changed (PROJECT.md §10.2). Playing forward we apply diffs one by
// one; to scrub backwards fast we keep a full copy of the state every KEYFRAME_EVERY frames and
// replay from the nearest one. Lives outside React state: the 3D scene reads it inside useFrame.
//
// Fire timing (VIEWER_BRIEF V5): from the same diffs we also keep, per cell, the minute it first ignited and the
// minute it first stopped BURNING (burned out, or put out by water), so the scene can draw a continuous front and tell
// flaming from smouldering cells (lib/fireTiming.ts).

import { CELL_STATES } from "../contract";
import type { Episode, EpisodeEnding, EpisodeFrame, EpisodeHeader } from "./episode";
import { flamingMinutes } from "./fireTiming";
import type { FrameSource } from "./frameSource";

const KEYFRAME_EVERY = 20;
export const STATE_CODE: Record<string, number> = Object.fromEntries(CELL_STATES.map((s, i) => [s, i]));

/** The ReplaySource of lib/frameSource.ts: a whole recorded episode, or the frames of a live one received so far. */
export class Replay implements FrameSource {
  /** False for a live episode still running (lib/live.ts): more frames will come, there is no ending yet. */
  readonly complete: boolean;
  readonly frames: EpisodeFrame[];
  readonly startHour: number;
  readonly config: Record<string, unknown>; // episode header config (scenario, fleet, crew routing)
  readonly header: EpisodeHeader; // the normalised header (lib/episode.ts): ids, window, statuses, places
  /** How the episode ended: Python's `ending` (format v2), or read from the frames before 4g (`recorded: false`). */
  readonly ending: EpisodeEnding;
  readonly state: Uint8Array; // current cell states (window_cells², from the map file)
  /** Cells changed by the last seek (for incremental tree updates); null = everything changed. */
  changed: number[] | null = null;
  version = 0; // bumps whenever `state` changes
  /** Number of BURNING cells at each frame (for the side panel; independent of `state`). */
  readonly burningAt: Int32Array;
  /** Minute each cell first became BURNING (−1 = never in this episode). */
  readonly igniteT: Float32Array;
  /** Minute each cell first stopped BURNING after igniting (Infinity = still burning at the end). */
  readonly leaveT: Float32Array;
  /** Minute water put the cell out (`extinguish` event, D135); Infinity = it was never put out. */
  readonly putOutT: Float32Array;
  /** Per cell, the recorded WET spans as [since, until, since, until, …]; until = Infinity while still wet at the end. */
  private wetSpans = new Map<number, number[]>();
  /** Flaming minutes per cell (from its land cover). */
  readonly flameMin: Float32Array;
  /** Frame index → cells whose flaming ends at that frame (they turn smouldering), for incremental restyling. */
  private smoulderAt = new Map<number, number[]>();
  private current = -1;
  private keyframes = new Map<number, Uint8Array>();
  private base: Uint8Array;

  /** `flaming`: the simulator's flaming minutes per cell (map layer `flaming_min`, D123); older map files have none and
   * fall back to the land-cover table of lib/fireTiming.ts. `live`: the frames of a running live episode (D124). */
  constructor(episode: Episode, nonfuel: Uint8Array, landcover?: ArrayLike<number>, flaming?: ArrayLike<number>, live = false) {
    this.complete = !live || episode.ending !== null;
    this.frames = episode.frames;
    this.header = episode.header;
    this.startHour = episode.header.startHour;
    this.config = episode.header.config;
    // The window size comes from the map file (one entry per cell), not from a constant: 128 in sim-v1, 192 since D89.
    this.state = new Uint8Array(nonfuel.length);
    this.base = new Uint8Array(nonfuel.length);
    for (let i = 0; i < nonfuel.length; i++) this.base[i] = nonfuel[i] ? STATE_CODE.NONFUEL : STATE_CODE.UNBURNED;
    // Build keyframes once (cheap: ~360 frames × a few dozen diffs).
    const s = this.base.slice();
    this.burningAt = new Int32Array(this.frames.length);
    const n = nonfuel.length;
    this.igniteT = new Float32Array(n).fill(-1);
    this.leaveT = new Float32Array(n).fill(Infinity);
    this.flameMin = flaming
      ? Float32Array.from(flaming)
      : Float32Array.from({ length: n }, (_, i) => flamingMinutes(landcover ? landcover[i] : -1));
    this.putOutT = new Float32Array(n).fill(Infinity);
    const side = Math.round(Math.sqrt(n));
    const cellM = this.header.cellM;
    let burning = 0;
    this.frames.forEach((frame, i) => {
      for (const e of frame.events) {
        if (e.type !== "extinguish") continue;
        const cell = Math.floor(e.y / cellM) * side + Math.floor(e.x / cellM);
        if (cell >= 0 && cell < n && this.putOutT[cell] === Infinity) this.putOutT[cell] = frame.t;
      }
      for (const [idx, name] of frame.fire) {
        const code = STATE_CODE[name];
        if (code === STATE_CODE.WET && s[idx] !== STATE_CODE.WET) {
          const spans = this.wetSpans.get(idx) ?? [];
          spans.push(frame.t, Infinity);
          this.wetSpans.set(idx, spans);
        } else if (s[idx] === STATE_CODE.WET && code !== STATE_CODE.WET) {
          const spans = this.wetSpans.get(idx)!;
          spans[spans.length - 1] = frame.t;
        }
        if (code === STATE_CODE.BURNING && this.igniteT[idx] < 0) this.igniteT[idx] = frame.t;
        else if (s[idx] === STATE_CODE.BURNING && this.igniteT[idx] >= 0 && this.leaveT[idx] === Infinity) this.leaveT[idx] = frame.t;
        burning += (code === STATE_CODE.BURNING ? 1 : 0) - (s[idx] === STATE_CODE.BURNING ? 1 : 0);
        s[idx] = code;
      }
      this.burningAt[i] = burning;
      if (i % KEYFRAME_EVERY === 0) this.keyframes.set(i, s.slice());
    });
    this.ending = episode.ending ?? endingFromFrames(this.frames, this.burningAt);
    // Frame at which each cell's flaming time is over (frames come every minute: frame index ≈ t).
    for (let c = 0; c < n; c++) {
      if (this.igniteT[c] < 0) continue;
      const end = this.igniteT[c] + this.flameMin[c];
      if (end >= this.leaveT[c]) continue; // went out (or was put out) while still flaming
      const f = this.frames.findIndex((fr) => fr.t >= end);
      if (f < 0) continue;
      const list = this.smoulderAt.get(f) ?? [];
      list.push(c);
      this.smoulderAt.set(f, list);
    }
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
      this.changed = diffs.map(([idx]) => idx).concat(this.smoulderAt.get(target) ?? []);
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

  /** Sim minutes since ignition at a fractional frame position (continuous between frames). */
  timeAt(position: number): number {
    const i = Math.max(0, Math.min(this.frames.length - 1, Math.floor(position)));
    const j = Math.min(this.frames.length - 1, i + 1);
    return this.frames[i].t + (this.frames[j].t - this.frames[i].t) * (position - i);
  }

  /** Is this BURNING cell past its flaming time at the current frame (smouldering, kept alive by the D2 rule)? */
  smouldering(cell: number): boolean {
    if (this.state[cell] !== STATE_CODE.BURNING || this.igniteT[cell] < 0) return false;
    return this.frames[this.current].t - this.igniteT[cell] >= this.flameMin[cell];
  }

  /** Was this cell put out by water (an `extinguish` event at or before the current frame) and is it BURNED now? */
  putOut(cell: number): boolean {
    return this.state[cell] === STATE_CODE.BURNED && this.putOutT[cell] <= this.frames[this.current].t;
  }

  /** The recorded WET span of a cell that contains minute `t`: when it was wetted and when the file shows it dry
   * again (`until` null = not recorded: still wet at the last frame, or a live episode still running). */
  wetSpan(cell: number, t: number): { since: number; until: number | null } | null {
    const spans = this.wetSpans.get(cell);
    if (!spans) return null;
    for (let k = 0; k < spans.length; k += 2) {
      if (t >= spans[k] && t < spans[k + 1]) return { since: spans[k], until: spans[k + 1] === Infinity ? null : spans[k + 1] };
    }
    return null;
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

/** Before Phase 4g Python writes no `ending`; the frames still tell it: an `escape` event (a burning window-border cell,
 * D104) ends the episode as escaped, no burning cell left = fire out, otherwise the 6 h limit stopped it. */
function endingFromFrames(frames: EpisodeFrame[], burningAt: Int32Array): EpisodeEnding {
  const last = frames.length - 1;
  const t = frames[last].t;
  const escape = frames.find((f) => f.events.some((e) => e.type === "escape"));
  if (escape) {
    const cells = escape.events.filter((e) => e.type === "escape").map((e) => e.cells?.[0]).filter((c): c is number => c != null);
    return { t: escape.t, reason: "escaped", escape_cells: cells, burned_ha: frames[last].metrics.burned_ha, value_lost: frames[last].metrics.value_lost, recorded: false };
  }
  const reason = burningAt[last] === 0 ? "fire_out" : "time_limit";
  return { t, reason, burned_ha: frames[last].metrics.burned_ha, value_lost: frames[last].metrics.value_lost, recorded: false };
}

// Advances the playhead every rendered frame and moves the replay to the matching sim frame.
// Runs first (priority −1) so every other component sees the updated state in the same frame.
// React state is only touched through `onTick`, throttled to 4 Hz (timeline + metrics panel; Phase 7: HUD ≤ 4 Hz).
// It only needs a FrameSource (lib/frameSource.ts: a replay now, a live WebSocket source later, V9). A live source
// may grow: the playhead then waits at the newest frame instead of stopping.

import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import type { FrameSource } from "../lib/frameSource";

export interface Playhead {
  position: number; // fractional frame index (1 frame = 1 sim-minute)
  playing: boolean;
  speed: number; // sim-minutes per real second
}

interface Props {
  replay: FrameSource;
  playhead: React.MutableRefObject<Playhead>;
  onTick: (frame: number) => void;
}

const REPORT_EVERY_S = 0.15; // ≈ 7 Hz (V6: 5–10 Hz) for numbers and a timeline; the 3D scene updates every frame

export default function Director({ replay, playhead, onTick }: Props) {
  const lastReport = useRef(0);
  const lastSent = useRef("");
  useFrame(({ clock }, delta) => {
    const p = playhead.current;
    if (p.playing) {
      p.position = Math.min(p.position + p.speed * Math.min(delta, 0.1), replay.length - 1);
      if (p.position >= replay.length - 1 && replay.complete) p.playing = false;
    }
    replay.seek(p.position);
    if (clock.elapsedTime - lastReport.current > REPORT_EVERY_S) {
      lastReport.current = clock.elapsedTime;
      // Only when something the HUD shows changed (V6): a paused replay re-renders no React at all.
      const key = `${Math.floor(p.position)}|${p.playing}|${replay.length}`;
      if (key !== lastSent.current) {
        lastSent.current = key;
        onTick(Math.floor(p.position));
      }
    }
  }, -1);
  return null;
}

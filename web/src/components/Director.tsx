// Advances the playhead every rendered frame and moves the replay to the matching sim frame.
// Runs first (priority −1) so every other component sees the updated state in the same frame.
// React state is only touched through `onTick`, throttled to ~10 Hz (timeline + metrics panel).

import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import type { Replay } from "../lib/replay";

export interface Playhead {
  position: number; // fractional frame index (1 frame = 1 sim-minute)
  playing: boolean;
  speed: number; // sim-minutes per real second
}

interface Props {
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  onTick: (frame: number) => void;
}

export default function Director({ replay, playhead, onTick }: Props) {
  const lastReport = useRef(0);
  useFrame(({ clock }, delta) => {
    const p = playhead.current;
    if (p.playing) {
      p.position = Math.min(p.position + p.speed * Math.min(delta, 0.1), replay.length - 1);
      if (p.position >= replay.length - 1) p.playing = false;
    }
    replay.seek(p.position);
    if (clock.elapsedTime - lastReport.current > 0.1) {
      lastReport.current = clock.elapsedTime;
      onTick(Math.floor(p.position));
    }
  }, -1);
  return null;
}

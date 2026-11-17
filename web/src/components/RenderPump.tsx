// Render on demand when nothing moves (V6, lossless performance).
//
// While the replay plays, the camera flies or the user touches the page, the canvas renders every frame as before.
// Once the replay is paused and nothing has happened for IDLE_MS, the canvas stops rendering (R3F "demand" mode): the
// picture on screen is the last frame, unchanged, and the GPU rests. Any input, a camera request, a seek or play
// wakes it at once. The flames and smoke stand still while idle, like everything else on a paused replay.

import { useThree } from "@react-three/fiber";
import { useEffect } from "react";
import type { CameraBus } from "../lib/camera";
import type { Playhead } from "./Director";

const IDLE_MS = 2500; // paused and untouched this long → stop rendering 🔴
const POLL_MS = 150;

// One waker per mounted canvas. A set, not one variable: on an episode switch the old canvas's tree is torn down after
// the new one has mounted, and its cleanup must not remove the new canvas's waker (V6).
const wakers = new Set<() => void>();
/** Render again now (a seek from a script, a data update while paused). */
export const wakeRender = () => wakers.forEach((w) => w());

export default function RenderPump({ playhead, bus }: { playhead: React.MutableRefObject<Playhead>; bus: CameraBus }) {
  const setFrameloop = useThree((s) => s.setFrameloop);
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => {
    let last = performance.now();
    let mode: "always" | "demand" = "always";
    const go = (want: "always" | "demand") => {
      if (want === mode) return;
      mode = want;
      setFrameloop(want);
      invalidate();
    };
    const poke = () => {
      last = performance.now();
      go("always");
    };
    wakers.add(poke);
    const events = ["pointerdown", "pointermove", "wheel", "keydown", "resize", "visibilitychange"] as const;
    events.forEach((e) => window.addEventListener(e, poke, { passive: true }));
    const id = window.setInterval(() => {
      const busy = playhead.current.playing || bus.goal != null || bus.preset != null || performance.now() - last < IDLE_MS;
      go(busy ? "always" : "demand");
    }, POLL_MS);
    return () => {
      window.clearInterval(id);
      events.forEach((e) => window.removeEventListener(e, poke));
      wakers.delete(poke);
      setFrameloop("always");
    };
  }, [setFrameloop, invalidate, playhead, bus]);
  return null;
}

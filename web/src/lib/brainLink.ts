// Brain mode big view (D242): the simulator tab and the Brain mode tab of the same browser stay on the same decision.
// One BroadcastChannel (same origin only, nothing leaves the browser):
//   simulator → big view  "sim"   every ~200 ms: the run on screen, the playhead position, playing or not
//   big view → simulator  "cmd"   move the playhead / play / pause (the simulator then plays, the big view follows)
//   big view → simulator  "slot"  the unit explained, so the 3D overlay draws the same unit's probabilities
// When no simulator tab answers, the big view plays the episode by itself.

export type LinkMessage =
  | {
      kind: "sim";
      run: string;
      position: number;
      playing: boolean;
      speed: number;
    }
  | { kind: "cmd"; run: string; position?: number; playing?: boolean }
  | { kind: "slot"; run: string; slot: number | null };

const NAME = "wildfire-brain-link";

/** Open the channel; `onMessage` gets every message from the other tabs. Returns send + close. */
export function openLink(onMessage: (m: LinkMessage) => void): {
  send: (m: LinkMessage) => void;
  close: () => void;
} {
  if (typeof BroadcastChannel === "undefined")
    return { send: () => undefined, close: () => undefined }; // old browser: no link
  const ch = new BroadcastChannel(NAME);
  ch.onmessage = (e: MessageEvent<LinkMessage>) => onMessage(e.data);
  return { send: (m) => ch.postMessage(m), close: () => ch.close() };
}

/** The URL of the big view for a run (same page, ?brain=page), so it works on the dev server and under /simulator/. */
export function bigViewUrl(run: string): string {
  return `${window.location.pathname}?run=${encodeURIComponent(run)}&brain=page`;
}

/** The URL of the simulator with Brain mode open on a run. */
export function simulatorUrl(run: string): string {
  return `${window.location.pathname}?run=${encodeURIComponent(run)}&brain=1`;
}

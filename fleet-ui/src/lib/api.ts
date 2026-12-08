// LOOKOUT ↔ WATCHTOWER (src/fleet/watchtower/_http.py, D228): one Server-Sent Events stream in, POST commands out.
// Plus the small browser-only hooks: a ticking clock, the sparkline history, the theme.
import { useEffect, useState } from "react";
import { DemoFleet } from "./demo";
import { addSnapshot, type History } from "./history";
import type { Command, CommandResult, Snapshot } from "./types";

export type StreamState = "connecting" | "live" | "lost";

/** True in the website build (`vite build --mode demo`, D253): the page runs the demo fleet instead of a hub. */
export const DEMO = import.meta.env.MODE === "demo";
const demo = DEMO ? new DemoFleet() : null;

/** The hub's latest snapshot and the sparkline history, kept current by its event stream (EventSource reconnects
 * by itself after a drop). */
export function useFleet(): { snap: Snapshot | null; stream: StreamState; history: History } {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [history, setHistory] = useState<History>({});
  const [stream, setStream] = useState<StreamState>("connecting");
  useEffect(() => {
    if (demo) {
      // The demo fleet: one snapshot a second, like a heartbeat; nothing goes over the network.
      const push = () => {
        const next = demo.tick();
        setSnap(next);
        setHistory((h) => addSnapshot(h, next));
        setStream("live");
      };
      push();
      const t = window.setInterval(push, 1000);
      return () => window.clearInterval(t);
    }
    const source = new EventSource("/api/events");
    source.addEventListener("state", (e) => {
      let next: Snapshot;
      try {
        next = JSON.parse((e as MessageEvent<string>).data) as Snapshot;
      } catch {
        setStream("lost"); // a snapshot the page cannot read: say so instead of freezing silently
        return;
      }
      setSnap(next);
      setHistory((h) => addSnapshot(h, next));
      setStream("live");
    });
    source.onerror = () => setStream("lost");
    return () => source.close();
  }, []);
  return { snap, stream, history };
}

/** Send one command to a PC; resolves with the PC's reply (or the hub's reason it was not delivered). */
export async function sendCommand(pc: string, cmd: Command, args: Record<string, unknown> = {}): Promise<CommandResult> {
  if (demo) return demo.command(pc, cmd);
  try {
    const res = await fetch(`/api/pcs/${encodeURIComponent(pc)}/command`, {
      method: "POST",
      // X-Fleet-UI: the hub refuses commands without it, so no other web page can send them (CSRF guard).
      headers: { "Content-Type": "application/json", "X-Fleet-UI": "1" },
      body: JSON.stringify({ cmd, args }),
    });
    return (await res.json()) as CommandResult;
  } catch (err) {
    return { ok: false, id: null, message: `The hub did not answer (${String(err)}).` };
  }
}

/** Unix seconds, updated every second, so "seen 4 s ago" counts up between heartbeats. */
export function useNow(): number {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => window.clearInterval(t);
  }, []);
  return now;
}

export type Theme = "system" | "dark" | "light";

function readTheme(): Theme {
  try {
    const v = window.localStorage.getItem("lookout-theme");
    return v === "dark" || v === "light" ? v : "system";
  } catch {
    return "system"; // storage blocked (private window): follow the OS
  }
}

/** The colour theme: the OS's, or the one chosen in the top bar (remembered in this browser only). Always resolved to
 * <html data-theme="dark|light">, so the stylesheet needs one block per theme; "system" follows OS changes live. */
export function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: light)");
    const apply = () => {
      const resolved = theme === "system" ? (media.matches ? "light" : "dark") : theme;
      document.documentElement.setAttribute("data-theme", resolved);
    };
    apply();
    try {
      window.localStorage.setItem("lookout-theme", theme);
    } catch {
      /* not remembered: fine */
    }
    if (theme !== "system") return;
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, [theme]);
  return [theme, setTheme];
}

/** Whether the first-time help has been shown in this browser (like the viewer's Brain mode help, D242). */
export function helpSeen(): boolean {
  try {
    return window.localStorage.getItem("lookout-help-seen") === "1";
  } catch {
    return true; // storage blocked: do not open it on every visit
  }
}

export function markHelpSeen(): void {
  try {
    window.localStorage.setItem("lookout-help-seen", "1");
  } catch {
    /* fine */
  }
}

// LOOKOUT ↔ WATCHTOWER (src/fleet/watchtower/_http.py, D228): one Server-Sent Events stream in, POST commands out.
// Plus the small browser-only hooks: a ticking clock, the sparkline history, the theme.
import { useEffect, useState } from "react";
import { addSnapshot, type History } from "./history";
import type { Command, CommandResult, Snapshot } from "./types";

export type StreamState = "connecting" | "live" | "lost";

/** The hub's latest snapshot and the sparkline history, kept current by its event stream (EventSource reconnects
 * by itself after a drop). */
export function useFleet(): { snap: Snapshot | null; stream: StreamState; history: History } {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [history, setHistory] = useState<History>({});
  const [stream, setStream] = useState<StreamState>("connecting");
  useEffect(() => {
    const source = new EventSource("/api/events");
    source.addEventListener("state", (e) => {
      const next = JSON.parse((e as MessageEvent<string>).data) as Snapshot;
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

/** The colour theme: the OS's, or the one chosen in the top bar (remembered in this browser only). */
export function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    const root = document.documentElement;
    if (theme === "system") root.removeAttribute("data-theme");
    else root.setAttribute("data-theme", theme);
    try {
      window.localStorage.setItem("lookout-theme", theme);
    } catch {
      /* not remembered: fine */
    }
  }, [theme]);
  return [theme, setTheme];
}

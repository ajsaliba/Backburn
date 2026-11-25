// LOOKOUT ↔ WATCHTOWER (src/fleet/watchtower/_http.py, D228): one Server-Sent Events stream in, POST commands out.
import { useEffect, useState } from "react";
import type { Command, CommandResult, Snapshot } from "./types";

export type StreamState = "connecting" | "live" | "lost";

/** The hub's latest snapshot, kept current by its event stream. EventSource reconnects by itself after a drop. */
export function useFleet(): { snap: Snapshot | null; stream: StreamState } {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [stream, setStream] = useState<StreamState>("connecting");
  useEffect(() => {
    const source = new EventSource("/api/events");
    source.addEventListener("state", (e) => {
      setSnap(JSON.parse((e as MessageEvent<string>).data) as Snapshot);
      setStream("live");
    });
    source.onerror = () => setStream("lost");
    return () => source.close();
  }, []);
  return { snap, stream };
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
    return { ok: false, id: null, message: `hub not reachable: ${String(err)}` };
  }
}

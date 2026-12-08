// The training's own output on one PC (the "log" command, last 200 lines), refreshed every 5 s while open, with a
// filter and "follow" (stay at the bottom). Warnings and errors are coloured so they stand out in a long log.
// The hub treats `log` as a quiet read (src/fleet/watchtower/hub.py `_QUIET`): polling it costs no event or push.
import { useCallback, useEffect, useRef, useState } from "react";
import { sendCommand } from "../lib/api";
import { TerminalIcon } from "./icons";

const REFRESH_MS = 5000; // one heartbeat

export function LogView({ pc, enabled }: { pc: string; enabled: boolean }) {
  const [lines, setLines] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [follow, setFollow] = useState(true);
  const box = useRef<HTMLPreElement>(null);

  const load = useCallback(async () => {
    const reply = await sendCommand(pc, "log", { lines: 200 });
    if (reply.ok) {
      setLines(reply.data?.lines ?? []);
      setError(null);
    } else setError(reply.message);
  }, [pc]);

  useEffect(() => {
    if (!enabled) return;
    void load();
    const t = window.setInterval(() => void load(), REFRESH_MS);
    return () => window.clearInterval(t);
  }, [load, enabled]);

  useEffect(() => {
    if (follow && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [lines, follow]);

  const shown = (lines ?? []).filter((l) => !filter || l.toLowerCase().includes(filter.toLowerCase()));

  return (
    <div className="surface flex h-[calc(100vh-15rem)] min-h-[24rem] flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex h-9 min-w-0 flex-1 items-center gap-2 rounded-[10px] border border-line bg-[var(--bg)]/50 px-3">
          <TerminalIcon className="shrink-0 text-faint" />
          <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter lines, for example WARNING or eval"
            className="min-w-0 flex-1 bg-transparent text-body outline-none placeholder:text-faint" aria-label="Filter the log" />
        </label>
        <label className="flex items-center gap-2 text-body text-muted">
          <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} className="accent-[var(--accent-ink)]" />
          Follow the end
        </label>
        <button type="button" className="btn" onClick={() => void load()} disabled={!enabled}>Refresh</button>
      </div>
      <pre ref={box} className="min-h-0 flex-1 overflow-auto rounded-xl border border-line-soft bg-[var(--bg)]/80 p-4 font-[ui-monospace,'Cascadia_Mono',Consolas,monospace] text-[0.78rem] leading-relaxed whitespace-pre">
        {!enabled ? <span className="text-muted">The log can be read while the PC is online.</span>
          : error ? <span className="text-danger">{error}</span>
          : lines === null ? <span className="text-muted">Loading the last 200 lines…</span>
          : shown.length === 0 ? <span className="text-muted">{filter ? "No line matches the filter." : "The training has not printed anything yet."}</span>
          : shown.map((l, i) => <span key={i} className={lineTone(l)}>{l + "\n"}</span>)}
      </pre>
      <p className="telemetry">Last {lines?.length ?? 0} lines the training printed · refreshed every 5 seconds</p>
    </div>
  );
}

function lineTone(line: string): string {
  if (/CRITICAL|ERROR|Traceback/.test(line)) return "text-danger";
  if (/WARNING/.test(line)) return "text-warning";
  return "";
}

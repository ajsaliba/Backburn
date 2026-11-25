// The last lines the training printed on one PC (the "log" command), fetched when opened and on Refresh.
import { useCallback, useEffect, useRef, useState } from "react";
import { sendCommand } from "../lib/api";

export function LogDrawer({ pc, onClose }: { pc: string; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [lines, setLines] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    const reply = await sendCommand(pc, "log", { lines: 200 });
    if (reply.ok) setLines(reply.data?.lines ?? []);
    else setError(reply.message);
  }, [pc]);

  useEffect(() => {
    ref.current?.showModal();
    void load();
  }, [load]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      className="m-auto flex h-[80vh] w-[min(64rem,calc(100%-2rem))] max-w-none flex-col rounded-lg border bg-panel p-0 text-text backdrop:bg-black/60"
      aria-label={`Training log of ${pc}`}
    >
      <header className="flex items-center justify-between gap-2 border-b px-4 py-3">
        <h2 className="font-semibold">
          {pc} <span className="font-normal text-muted">· last {lines?.length ?? "…"} lines</span>
        </h2>
        <div className="flex gap-2">
          <button type="button" className="btn" onClick={() => void load()}>Refresh</button>
          <button type="button" className="btn" onClick={onClose}>Close</button>
        </div>
      </header>
      <pre className="min-h-0 flex-1 overflow-auto p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap">
        {error ? <span className="text-bad">{error}</span> : lines === null ? "Loading…" : lines.join("\n") || "(no output yet)"}
      </pre>
    </dialog>
  );
}

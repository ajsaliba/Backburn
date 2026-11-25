// Stop is the only command that cannot be undone, so it asks the admin to type the PC's name (native <dialog>: focus
// stays inside, Esc cancels).
import { useEffect, useRef, useState } from "react";
import { StopIcon } from "./icons";

export function StopDialog({ pc, onConfirm, onCancel }: { pc: string; onConfirm: () => void; onCancel: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [typed, setTyped] = useState("");
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  const ok = typed.trim() === pc;
  return (
    <dialog ref={ref} onClose={onCancel} aria-labelledby="stop-title"
      className="m-auto w-[min(30rem,calc(100%-2rem))] rounded-xl border border-line bg-panel p-0 text-text shadow-2xl backdrop:bg-black/60">
      <form method="dialog" onSubmit={(e) => { e.preventDefault(); if (ok) onConfirm(); }} className="p-5">
        <h2 id="stop-title" className="flex items-center gap-2 text-lg font-semibold">
          <StopIcon className="text-bad" /> Stop the training on {pc}?
        </h2>
        <ul className="mt-3 grid gap-1.5 text-sm text-muted">
          <li>The training gets an interrupt, and is killed if it has not ended after the grace time (60 s).</li>
          <li>A stopped run cannot continue: a new run starts from zero.</li>
          <li>The checkpoints already saved in the run folder stay. To pause instead, use Pause.</li>
        </ul>
        <label className="mt-4 block text-sm">
          Type <span className="font-semibold">{pc}</span> to confirm
          <input autoFocus value={typed} onChange={(e) => setTyped(e.target.value)} spellCheck={false}
            className="mt-1.5 h-9 w-full rounded-md border border-line bg-raised px-3 text-sm outline-none focus:border-bad" />
        </label>
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" className="btn" onClick={onCancel}>Cancel</button>
          <button type="submit" className="btn border-bad bg-bad text-white disabled:opacity-40" disabled={!ok}>
            <StopIcon /> Stop training
          </button>
        </div>
      </form>
    </dialog>
  );
}

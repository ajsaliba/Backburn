// Stop is the only command that cannot be undone, so it asks the admin to type the PC's name (native <dialog>: focus
// stays inside, Esc cancels). The hazard band on top says "irreversible" before a word is read (D205).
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
      className="surface rise m-auto w-[min(32rem,calc(100%-2rem))] overflow-hidden p-0 text-fg backdrop:bg-black/65">
      <div className="hazard h-2" aria-hidden />
      <form method="dialog" onSubmit={(e) => { e.preventDefault(); if (ok) onConfirm(); }} className="p-6">
        <p className="telemetry text-danger">Irreversible</p>
        <h2 id="stop-title" className="mt-1 flex items-center gap-2 text-head font-semibold">
          <StopIcon className="text-danger" /> Stop the training on {pc}?
        </h2>
        <ul className="mt-4 grid list-disc gap-1.5 pl-5 text-body text-muted marker:text-faint">
          <li>The training gets an interrupt, and is killed if it has not ended after the grace time (60 s).</li>
          <li>A stopped run cannot continue: a new run starts from zero.</li>
          <li>The checkpoints already saved in the run folder stay. To pause instead, use Pause.</li>
        </ul>
        <label className="mt-5 block text-body">
          Type <span className="font-semibold text-fg">{pc}</span> to confirm
          <input autoFocus value={typed} onChange={(e) => setTyped(e.target.value)} spellCheck={false} autoComplete="off"
            className="mt-2 h-10 w-full rounded-[10px] border border-line bg-[var(--bg)] px-3 text-body outline-none focus:border-danger" />
        </label>
        <div className="mt-6 flex justify-end gap-2">
          <button type="button" className="btn" onClick={onCancel}>Cancel</button>
          <button type="submit" className="btn border-danger bg-danger text-white" disabled={!ok}>
            <StopIcon /> Stop training
          </button>
        </div>
      </form>
    </dialog>
  );
}

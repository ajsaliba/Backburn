// "Are you sure?" for the one command that cannot be undone (stop). Native <dialog>: focus trap and Esc for free.
import { useEffect, useRef } from "react";

interface Props {
  title: string;
  body: string;
  action: string;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({ title, body, action, onConfirm, onCancel }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onClose={onCancel}
      className="m-auto max-w-md rounded-lg border bg-panel p-5 text-text backdrop:bg-black/60"
      aria-labelledby="confirm-title"
    >
      <h2 id="confirm-title" className="text-lg font-semibold">{title}</h2>
      <p className="mt-2 text-sm text-muted">{body}</p>
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" className="btn" autoFocus onClick={onCancel}>Cancel</button>
        <button type="button" className="btn btn-danger border-bad/60" onClick={onConfirm}>{action}</button>
      </div>
    </dialog>
  );
}

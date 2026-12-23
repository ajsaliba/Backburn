// "How to read LOOKOUT": the states and their colours, the budget strip, what each command does and the keys.
// Opens from the top bar, with "?", and once by itself on the first visit (like the viewer's Brain mode help, D242).
// Sections carry the site's code lines ("01 / States", D205).
import { useEffect, useRef, type ReactNode } from "react";
import { CloseIcon, PauseIcon, PingIcon, PlayIcon, StopIcon } from "./icons";

export function HelpDialog({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const ok = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    ref.current?.showModal();
    ok.current?.focus(); // after showModal: it would otherwise put focus on the first button (Close)
  }, []);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="help-title"
      className="surface rise m-auto max-h-[min(46rem,calc(100%-2rem))] w-[min(46rem,calc(100%-2rem))] p-0 text-fg backdrop:bg-black/65">
      <div className="flex items-start justify-between gap-4 border-b border-line-soft px-6 pt-5 pb-4">
        <div>
          <p className="telemetry">Lookout · help</p>
          <h2 id="help-title" className="mt-1 text-head font-semibold">How to read the training fleet</h2>
          <p className="mt-1 text-body text-muted">
            Each training PC runs SENTRY next to its training; it reports to the hub on this PC (WATCHTOWER) every 5
            seconds. This page shows what the hub knows and sends your commands through it.
          </p>
        </div>
        <button type="button" className="icon-btn shrink-0" onClick={onClose} aria-label="Close the help"><CloseIcon /></button>
      </div>

      <div className="grid gap-6 px-6 py-5">
        <Section code="01" title="States">
          <dl className="grid gap-2 sm:grid-cols-2">
            <State dot="bg-success" term="Training">the run is learning.</State>
            <State dot="bg-warning beat" term="Paused">every training process is suspended; the budget clock stops too.</State>
            <State dot="bg-danger" term="Crashed · No heartbeat · Disconnected">needs an admin. A striped band marks it.</State>
            <State dot="bg-faint" term="Not started · Finished · Watching">nothing to do; Watching = reported, not controlled.</State>
          </dl>
        </Section>

        <Section code="02" title="The 72-hour budget">
          <div className="relative h-5 overflow-hidden rounded-md bg-line-soft" aria-hidden>
            <div className="heat-fill absolute inset-y-0 left-0 w-[42%]" />
            <div className="hatch absolute inset-y-0 left-[42%] w-[8%] border-l-2 border-warning" />
          </div>
          <p className="mt-2 text-body text-muted">
            The <span className="text-fg">heat line</span> is training time used, the <span className="text-fg">amber hatching</span> is
            paused time, which does not count against the budget, and the rest is what is left. If the run is slower than
            planned, an amber note says how much of the plan the budget will reach. The thin heat line under the top bar is the
            fleet's mean progress.
          </p>
        </Section>

        <Section code="03" title="Commands">
          <dl className="grid gap-2 text-body">
            <Cmd icon={<PauseIcon />} term="Pause training">suspends the training processes. Nothing is lost; GPU memory stays held.</Cmd>
            <Cmd icon={<PlayIcon />} term="Resume training">wakes them; the pause is left out of the budget.</Cmd>
            <Cmd icon={<StopIcon className="text-danger" />} term="Stop">ends the run for good (you type the PC's name first). Saved checkpoints stay.</Cmd>
            <Cmd icon={<PingIcon />} term="Ping">checks the PC answers. A grey "waiting" note means the command was sent but the PC has not answered within 5 s; it may still act.</Cmd>
          </dl>
        </Section>

        <Section code="04" title="Keys">
          <dl className="grid gap-2 text-body sm:grid-cols-2">
            <Key keys={["↑", "↓"]}>next or previous PC (in the fleet list)</Key>
            <Key keys={["Home", "End"]}>first or last PC</Key>
            <Key keys={["?"]}>open this help</Key>
            <Key keys={["Esc"]}>close a dialog</Key>
          </dl>
        </Section>
      </div>

      <div className="flex justify-end border-t border-line-soft px-6 py-4">
        <button ref={ok} type="button" className="btn btn-primary" onClick={onClose}>Got it</button>
      </div>
    </dialog>
  );
}

function Section({ code, title, children }: { code: string; title: string; children: ReactNode }) {
  return (
    <section>
      <p className="telemetry mb-2.5"><span className="text-accent-ink">{code}</span> / {title}</p>
      {children}
    </section>
  );
}

// A <dl> group may hold only <dt> and <dd> (screen readers read it as term + meaning), so the dot or icon sits inside
// the <dt>, placed in the group's left padding (8 px dot or 16 px icon + the 10 px gap).
function State({ dot, term, children }: { dot: string; term: string; children: ReactNode }) {
  return (
    <div className="relative pl-[18px] text-body">
      <dt className="inline font-medium">
        <span className={`absolute top-1.5 left-0 size-2 rounded-full ${dot}`} aria-hidden />
        {term}:{" "}
      </dt>
      <dd className="inline text-muted">{children}</dd>
    </div>
  );
}

function Cmd({ icon, term, children }: { icon: ReactNode; term: string; children: ReactNode }) {
  return (
    <div className="relative pl-[26px]">
      <dt className="inline font-medium">
        <span className="absolute top-0.5 left-0 text-muted" aria-hidden>{icon}</span>
        {term}:{" "}
      </dt>
      <dd className="inline text-muted">{children}</dd>
    </div>
  );
}

function Key({ keys, children }: { keys: string[]; children: ReactNode }) {
  return (
    <div className="flex items-center gap-2.5">
      <dt className="flex shrink-0 gap-1">{keys.map((k) => <kbd key={k} className="kbd">{k}</kbd>)}</dt>
      <dd className="text-muted">{children}</dd>
    </div>
  );
}

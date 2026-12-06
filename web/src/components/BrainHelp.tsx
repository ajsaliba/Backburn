// Brain mode help for first-time viewers (D242): an ⓘ explainer on every box, "Explain all", a glossary and a short
// guided tour. The words live in lib/brainHelp.ts; this file only shows them.

import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { GLOSSARY, HELP, TOUR, type HelpKey } from "../lib/brainHelp";
import { IconClose } from "./icons";

/** "Explain all": when true, every box shows its explanation open. */
export const ExplainAll = createContext(false);

const TOUR_KEY = "wf-brain-tour-done";
const EXPLAIN_KEY = "wf-brain-explain";
// Browser storage is a convenience only (it can be missing in a private window): every access is guarded.
const readFlag = (k: string) => {
  try {
    return window.localStorage.getItem(k);
  } catch {
    return null;
  }
};
const writeFlag = (k: string, v: string) => {
  try {
    window.localStorage.setItem(k, v);
  } catch {
    /* no storage: the choice lasts for this page only */
  }
};
/** First visit in this browser: the tour opens by itself once. */
export const tourSeen = () => readFlag(TOUR_KEY) === "1";
export const rememberTour = () => writeFlag(TOUR_KEY, "1");
export const explainRemembered = (fallback: boolean) => {
  const v = readFlag(EXPLAIN_KEY);
  return v == null ? fallback : v === "1";
};
export const rememberExplain = (on: boolean) =>
  writeFlag(EXPLAIN_KEY, on ? "1" : "0");

/** The ⓘ button of a box (sits in its title row). */
export function InfoButton({
  open,
  onToggle,
  title,
}: {
  open: boolean;
  onToggle: () => void;
  title: string;
}) {
  return (
    <button
      type="button"
      className={`brain-info ${open ? "is-open" : ""}`}
      aria-expanded={open}
      aria-label={
        open ? `Hide the explanation of ${title}` : `What is ${title}?`
      }
      data-tip={open ? "Hide the explanation" : "What is this? How to read it"}
      data-tip-pos="bottom"
      onClick={onToggle}
    >
      i
    </button>
  );
}

/** The explanation of a box: what it shows, how to read it, why it matters. */
export function Explainer({ k }: { k: HelpKey }) {
  const h = HELP[k];
  return (
    <div
      className="brain-explainer mb-3 rounded-xl border p-3"
      role="note"
      aria-label={`Explanation: ${h.title}`}
    >
      <p className="text-body text-fg">{h.what}</p>
      <div className="telemetry mb-1 mt-2 text-accent-ink">How to read it</div>
      <ul className="list-disc space-y-0.5 pl-4 text-label text-fg">
        {h.read.map((r, i) => (
          <li key={i}>{r}</li>
        ))}
      </ul>
      <p className="mt-2 text-label text-muted">
        <span className="font-semibold text-fg">Why it matters: </span>
        {h.why}
      </p>
    </div>
  );
}

/** Open / closed state of one box's explanation; "Explain all" opens them all, a click still closes one. */
export function useExplain(): [boolean, () => void] {
  const all = useContext(ExplainAll);
  const [own, setOwn] = useState<boolean | null>(null);
  useEffect(() => setOwn(null), [all]); // flipping "Explain all" resets every box to it
  const open = own ?? all;
  return [open, () => setOwn(!open)];
}

/** The glossary: every term the panel uses, searchable. */
export function Glossary({ onClose }: { onClose: () => void }) {
  const [q, setQ] = useState("");
  const list = useMemo(() => {
    const s = q.trim().toLowerCase();
    return s
      ? GLOSSARY.filter(
          (g) =>
            g.term.toLowerCase().includes(s) ||
            g.plain.toLowerCase().includes(s),
        )
      : GLOSSARY;
  }, [q]);
  useEffect(() => {
    const down = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", down);
    return () => window.removeEventListener("keydown", down);
  }, [onClose]);
  return (
    <div
      className="absolute inset-0 z-30 flex justify-end"
      style={{ background: "color-mix(in srgb, var(--bg) 55%, transparent)" }}
      onClick={onClose}
    >
      <div
        className="surface flex h-full w-[min(440px,100%)] flex-col rounded-l-[20px]"
        role="dialog"
        aria-label="Glossary"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 border-b border-line px-4 py-3">
          <h3 className="text-head font-semibold text-fg">Glossary</h3>
          <span className="text-micro text-muted">{GLOSSARY.length} terms</span>
          <button
            className="icon-btn ml-auto"
            aria-label="Close the glossary (Esc)"
            onClick={onClose}
          >
            <IconClose size={16} />
          </button>
        </div>
        <div className="px-4 pt-3">
          <input
            autoFocus
            className="h-9 w-full rounded-md border border-line bg-transparent px-3 text-body text-fg placeholder:text-faint focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-accent/60"
            placeholder="Search a term (logit, advantage, mask…)"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="Search the glossary"
          />
        </div>
        <dl className="scroll-thin min-h-0 flex-1 space-y-2.5 overflow-y-auto px-4 py-3">
          {list.map((g) => (
            <div key={g.term}>
              <dt className="text-label font-semibold text-fg">{g.term}</dt>
              <dd className="text-label text-muted">{g.plain}</dd>
            </div>
          ))}
          {!list.length && (
            <p className="text-label text-muted">No term matches “{q}”.</p>
          )}
        </dl>
      </div>
    </div>
  );
}

/** The guided tour: one card at a time; the part it talks about is outlined and scrolled into view. */
export function Tour({
  root,
  onTab,
  onClose,
}: {
  root: React.RefObject<HTMLElement | null>;
  onTab: (t: "decision" | "network" | "critic" | "training") => void;
  onClose: () => void;
}) {
  const [i, setI] = useState(0);
  const [side, setSide] = useState<"left" | "right" | "center">("center"); // the card sits on the side away from the target
  const step = TOUR[i];
  const last = i === TOUR.length - 1;
  useEffect(() => {
    if (step.tab) onTab(step.tab);
    let el: Element | null = null;
    // after the tab has rendered: outline the target and bring it into view
    const id = window.setTimeout(() => {
      el = step.target
        ? (root.current?.querySelector(`[data-tour="${step.target}"]`) ?? null)
        : null;
      el?.classList.add("brain-tour-focus");
      el?.scrollIntoView({ block: "nearest", behavior: "smooth" });
      const box = root.current?.getBoundingClientRect();
      const r = el?.getBoundingClientRect();
      // a wide target (the timeline, the tabs): centred; otherwise the half of the panel the target does not cover
      setSide(
        !r || !box || r.width > box.width * 0.6
          ? "center"
          : r.left + r.width / 2 > box.left + box.width / 2
            ? "left"
            : "right",
      );
    }, 60);
    return () => {
      window.clearTimeout(id);
      el?.classList.remove("brain-tour-focus");
    };
  }, [i, step, root, onTab]);
  const close = () => {
    rememberTour();
    onClose();
  };
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
      else if (e.key === "ArrowRight" && !last) setI(i + 1);
      else if (e.key === "ArrowLeft" && i > 0) setI(i - 1);
    };
    window.addEventListener("keydown", down);
    return () => window.removeEventListener("keydown", down);
  });
  return (
    <div
      className={`brain-tour surface pointer-events-auto absolute bottom-4 z-30 w-[min(460px,calc(100%-2rem))] rounded-2xl p-4 ${side === "center" ? "left-1/2 -translate-x-1/2" : side === "left" ? "left-4" : "right-4"}`}
      role="dialog"
      aria-label={`Guide, step ${i + 1} of ${TOUR.length}`}
    >
      <div className="mb-1 flex items-center gap-2">
        <span className="telemetry text-accent-ink">
          Guide · {i + 1} / {TOUR.length}
        </span>
        <button
          className="icon-btn ml-auto"
          aria-label="Close the guide (Esc)"
          onClick={close}
        >
          <IconClose size={14} />
        </button>
      </div>
      <h3 className="text-title font-semibold text-fg">{step.title}</h3>
      <p className="mt-1 text-body text-fg">{step.body}</p>
      <div className="mt-3 flex items-center gap-2">
        <div className="flex gap-1" aria-hidden>
          {TOUR.map((_, j) => (
            <span
              key={j}
              className="h-1.5 w-1.5 rounded-full"
              style={{ background: j === i ? "var(--accent)" : "var(--line)" }}
            />
          ))}
        </div>
        <button className="btn ml-auto h-8" onClick={close}>
          {last ? "Close" : "Skip"}
        </button>
        {i > 0 && (
          <button className="btn h-8" onClick={() => setI(i - 1)}>
            Back
          </button>
        )}
        {!last && (
          <button className="btn-primary h-8" onClick={() => setI(i + 1)}>
            {i === 0 ? "Show me" : "Next"}
          </button>
        )}
      </div>
    </div>
  );
}

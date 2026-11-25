// The 72-hour budget of one run, as LOOKOUT draws it (pure, tested in fleet.test.ts).
// COMMANDER counts the budget on its pause-aware clock (D229): elapsed_h and deadline_h already leave paused time out.
import type { PcStatus } from "./types";

export interface BudgetView {
  budgetH: number; // the whole budget (72)
  activeH: number; // used so far (paused time not counted)
  pausedH: number; // paused so far (not counted)
  leftH: number; // budget left
  usedPct: number; // activeH of budgetH, 0–100
  clockStopped: boolean; // paused right now: the budget is not running
  runLeftH: number | null; // time the remaining planned decisions need at the current speed
  coverPct: number | null; // share of the planned decisions the budget will reach (100 = the plan fits)
}

/** null until the run's plan and first progress record are known. */
export function budgetView(st: PcStatus | null | undefined): BudgetView | null {
  const run = st?.run;
  if (!st || !run || run.budget_h == null || run.elapsed_h == null) return null;
  const budgetH = run.budget_h;
  const activeH = Math.min(run.elapsed_h, budgetH);
  const leftH = Math.max(run.deadline_h ?? budgetH - activeH, 0);
  const pausedH = Math.max(st.paused_s / 3600, run.paused_h ?? 0);
  let runLeftH: number | null = null;
  let coverPct: number | null = null;
  if (run.planned && run.decisions != null && run.decisions_per_s && run.decisions_per_s > 0) {
    const leftDecisions = Math.max(run.planned - run.decisions, 0);
    runLeftH = leftDecisions / run.decisions_per_s / 3600;
    const reachable = run.decisions + run.decisions_per_s * leftH * 3600;
    coverPct = Math.min(100, (100 * reachable) / run.planned);
  }
  return {
    budgetH,
    activeH,
    pausedH,
    leftH,
    usedPct: Math.min(100, (100 * activeH) / budgetH),
    clockStopped: st.state === "paused",
    runLeftH,
    coverPct,
  };
}

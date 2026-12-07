// Brain mode: pick the fire (map) and the RL version to look inside. Each pair is one recorded episode with its brain
// trace (`scripts/record_validation_replays.py` + `train_commander.py --explain --spec <fire> --label <version>`), so
// switching changes the episode on screen and the trace follows it. Under each version: how it did on this fire, from
// the trace's own ending (nothing is computed here).

import { brainScenarios, scenarioOf, VERSIONS, versionName, type BrainIndexEntry } from "../lib/brain";
import { hectares, mapLabel } from "../lib/labels";

export default function BrainSwitcher({ brains, runId, onPick, compact }: { brains: BrainIndexEntry[]; runId: string; onPick: (runId: string) => void; compact?: boolean }) {
  const groups = brainScenarios(brains);
  const current = brains.find((b) => b.run_id === runId);
  if (!current || groups.length === 0) return null;
  const here = groups.find((g) => g.scenario === scenarioOf(current)) ?? groups[0];
  const label = current.label ?? "ppo";
  // known versions first (picker order), then any other model traced on this fire
  const labels = [...VERSIONS.map((v) => v.label).filter((l) => here.byLabel[l]), ...Object.keys(here.byLabel).filter((l) => !VERSIONS.some((v) => v.label === l))];
  const pickMap = (scenario: string) => {
    const g = groups.find((x) => x.scenario === scenario);
    if (!g) return;
    const same = g.byLabel[label] ?? Object.values(g.byLabel)[0]; // keep the version when this fire has it
    onPick(same.run_id);
  };
  const best = Math.max(...labels.map((l) => here.byLabel[l].ending?.return ?? -Infinity));
  return (
    <div className={`rounded-xl border border-line p-2 ${compact ? "mt-2" : ""}`} data-tour="switcher">
      <div className="flex flex-wrap items-center gap-2">
        <label className="telemetry text-faint" htmlFor="brain-map">
          Map
        </label>
        <select id="brain-map" className="btn h-8 min-w-0 flex-1 px-2" value={here.scenario} onChange={(e) => pickMap(e.target.value)} data-tip="The fire to look at: every version was recorded on the same fire, same wind and same fleet" data-tip-pos="bottom">
          {groups.map((g) => (
            <option key={g.scenario} value={g.scenario}>
              {mapLabel(g.map)}
              {/_(\d+)_v\d+$/.test(g.scenario) ? ` · fire ${g.scenario.match(/_(\d+)_v\d+$/)?.[1]}` : ""}
            </option>
          ))}
        </select>
      </div>
      <div className="mt-2 grid gap-1.5" style={{ gridTemplateColumns: `repeat(${Math.max(1, labels.length)}, minmax(0, 1fr))` }} role="radiogroup" aria-label="RL version">
        {labels.map((l) => {
          const e = here.byLabel[l];
          const on = l === label;
          const end = e.ending;
          return (
            <button
              key={l}
              role="radio"
              aria-checked={on}
              className="btn h-auto flex-col items-start gap-0.5 px-2.5 py-1.5 text-left"
              style={on ? { borderColor: "var(--accent)", background: "var(--tint-active)" } : undefined}
              onClick={() => onPick(e.run_id)}
              data-tip={VERSIONS.find((v) => v.label === l)?.what ?? `model ${e.model}`}
              data-tip-pos="bottom"
            >
              <span className="text-label font-semibold text-fg">{versionName(l)}</span>
              {end && (
                <span className="font-mono text-micro tabular-nums text-muted">
                  {hectares(end.burned_ha)} · return {end.return.toFixed(2)}
                  {end.return === best && labels.length > 1 ? " ★" : ""}
                  {end.escaped ? " · escaped" : end.fire_out ? " · fire out" : ""}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}

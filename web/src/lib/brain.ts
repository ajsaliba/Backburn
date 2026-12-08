// Brain mode (D241): the trained commander's brain trace, written by COMMANDER
// (`scripts/train_commander.py --explain`, src/agents/_explain.py) next to the recorded episode of the same scenario.
// The viewer only draws what the trace records (truth first): probabilities, activations, saliency and the critic's
// numbers are the network's own, computed in Python. Nothing here runs a network.

const BASE = `${import.meta.env.BASE_URL}data/brain`;

/** [lo, hi, base64 uint8]: an array scaled from [lo, hi] to 0–255 (lossy, for drawing only). */
export type Q8 = [number, number, string];

export interface LayerInfo {
  id: string;
  name: string;
  shape: number[];
  params: number;
  what: string;
}

export interface UnitThought {
  slot: number;
  id: string; // "heli_1": the episode's unit id
  type: "heli" | "engine" | "handcrew" | "drone";
  sector: number;
  mode: number;
  p_sector: number;
  p_mode: number;
  sector_probs: number[]; // 64, after the mask (sum 1)
  mode_probs: number[];
  top: [number, number][]; // five most likely sectors [sector, p]
  allowed_sectors: number;
  allowed_modes: boolean[];
  entropy: number; // of the sector choice, nats (ln 64 = 4.16 = no preference)
  held_sector: number | null; // the sector it holds now (the keep bonus goes there)
  keep_bonus: number;
  raw_logit_chosen: number;
  teacher: [number, number]; // what the teacher rule would order in the same state
  saliency: Q8; // (side/2)², where a change of the input would change this order most
  evidence: Record<string, number>; // shares (sum 1) of |gradient × input| per input channel / status group
}

export interface DecisionThought {
  k: number;
  t: number; // sim-minute of the decision (= the episode frame with that t)
  value: number; // critic V(s), env reward units
  value_scaled: number;
  reward: number; // reward received for this decision's 5 minutes, env units
  td: number; // δ = r + γ V(s') − V(s)
  advantage: number; // GAE
  ret: number; // discounted return-to-go (Monte Carlo)
  action: number[];
  info: { burned_ha?: number; value_lost?: number; flight_min?: number };
  grid: Record<string, Q8>; // the channels that change, side²
  conv1: { channels: number[]; maps: Q8[]; mean: Q8; channel_means: number[] };
  sector: Q8; // [64 ch, 8, 8]
  dense: { grid_feat: Q8; vec_feat: Q8; actor: Q8; critic: Q8 };
  units: UnitThought[];
}

export interface TrainingStory {
  run: string;
  smoke: boolean;
  commit: string | null;
  settings: { ppo?: Record<string, unknown>; bc?: Record<string, unknown>; network?: Record<string, unknown>; curriculum?: { name: string }[]; budget?: Record<string, unknown> };
  bc: { teacher?: string; samples?: number; epochs?: { epoch: number; actor_loss: number; value_loss: number; agree: number; agree_dim: number; held_out_actor_loss: number }[] } | null;
  stages: { name: string; decisions: number; planned: number; seconds: number; decisions_per_s: number }[] | null;
  evals: { decisions: number; return_mean: number; burned_ha_mean: number; escape_rate: number; baselines: Record<string, number> }[];
  updates: Record<string, number | string>[];
  rollouts: { decisions: number; decisions_per_s: number; stage: string; elapsed_h: number }[];
  checks: Record<string, unknown> | null;
  reward_scale: { reward_scale: number; how: string } | null;
  model_meta: Record<string, unknown> | null;
}

export interface BrainTrace {
  format: "brain-trace";
  format_version: number;
  contract_version: number;
  run_id: string;
  created: string;
  scenario: { tile: string; seed: number; start_hour: number };
  // label: the model's name ("ppo", "U1b" ...); kind: "sector" = SectorCNN actor + keep bonus, "unit" = unit-centric
  // actor without a keep bonus (src/agents/_unitnet.py). Both are absent in traces written before 2026-12-07 (= ppo, sector).
  model: { path: string; label?: string; kind?: "sector" | "unit"; teacher: string; reward_scale: number; gamma: number; gae_lambda: number; keep_weight: number[]; layers: LayerInfo[] };
  grid_side: number;
  sectors_per_side: number;
  channels: string[];
  static: Record<string, Q8>;
  ending: { terminated: boolean; truncated: boolean; escaped: boolean; fire_out: boolean; minutes: number; burned_ha: number; value_lost: number; return: number };
  decisions: DecisionThought[];
  training: TrainingStory;
}

export interface BrainIndexEntry {
  run_id: string;
  model: string;
  label?: string; // the model's name: "lab_ppo" (original 72 h PPO), "U1b" (fine-tuned) ...
  scenario?: string; // the fire: every model's trace of the same fire shares it (the map picker)
  map?: string; // the tile window id (tile + window), for the map's name
  ending?: BrainTrace["ending"]; // how this model did on this fire (the version picker shows it)
  training_run: string;
  smoke: boolean;
  decisions: number;
  created: string;
}

/** The model's display name: its label (U1b ...), or "PPO" for the original commander and older traces. */
export const modelName = (trace: BrainTrace) => versionName(trace.model.label);
/** True for the unit-centric actor (no keep bonus; "is this my current sector" is one of its inputs). */
export const isUnitNet = (trace: BrainTrace) => trace.model.kind === "unit";

// ---------------------------------------------------------------- versions and maps (the switcher)

/** The RL versions the viewer explains, in picker order (labels written by `train_commander.py --explain --label`). */
export const VERSIONS: { label: string; name: string; short: string; what: string }[] = [
  { label: "lab_ppo", name: "Original PPO (72 h)", short: "Original", what: "behaviour cloning from nearest, then 72 hours of PPO on the lab PCs (checkpoint full_3366240, chosen on validation)" },
  { label: "U1b", name: "Fine-tuned (U1b)", short: "Fine-tuned", what: "Charbel's fine-tuning: R1's critic with a new unit-centric actor, trained on nearest's and the lookahead's orders with moves weighted up (2026-12-06)" },
];
export const versionOf = (label: string | undefined) => VERSIONS.find((v) => v.label === label);
export const versionName = (label: string | undefined) => versionOf(label)?.name ?? (label && label !== "ppo" ? label : "PPO");

/** The fire an entry explains: its `scenario`, or (older traces) the run id without the model label. */
export const scenarioOf = (e: BrainIndexEntry) => e.scenario ?? e.run_id.replace(new RegExp(`_${e.label ?? "ppo"}(_s\\d+)?$`), "$1");

/** Index entries grouped by fire, in index order: [{ scenario, map, byLabel }]. */
export function brainScenarios(brains: BrainIndexEntry[]): { scenario: string; map: string; byLabel: Record<string, BrainIndexEntry> }[] {
  const groups = new Map<string, { scenario: string; map: string; byLabel: Record<string, BrainIndexEntry> }>();
  for (const e of brains) {
    const key = scenarioOf(e);
    const g = groups.get(key) ?? { scenario: key, map: e.map ?? key, byLabel: {} };
    g.byLabel[e.label ?? "ppo"] = e;
    groups.set(key, g);
  }
  return [...groups.values()];
}

/** The runs that have a brain trace (empty when there is none: Brain mode then says how to make one). */
export async function listBrains(): Promise<BrainIndexEntry[]> {
  try {
    const res = await fetch(`${BASE}/index.json`);
    return res.ok ? ((await res.json()) as BrainIndexEntry[]) : [];
  } catch {
    return [];
  }
}

export async function loadBrain(runId: string): Promise<BrainTrace> {
  const res = await fetch(`${BASE}/${runId}.json.gz`);
  if (!res.ok) throw new Error(`brain trace ${runId}: HTTP ${res.status}`);
  const bytes = new Uint8Array(await res.arrayBuffer());
  const isGzip = bytes[0] === 0x1f && bytes[1] === 0x8b; // some servers already unzipped it (Content-Encoding)
  const text = isGzip ? await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text() : new TextDecoder().decode(bytes);
  const trace = JSON.parse(text) as BrainTrace;
  if (trace.format !== "brain-trace" || trace.format_version !== 1) throw new Error(`brain trace format v${trace.format_version}: this viewer reads v1`);
  return trace;
}

// ---------------------------------------------------------------- decoding

const cache = new WeakMap<Q8, Float32Array>();
/** A Q8 back to floats (cached per array object). */
export function decode(q: Q8): Float32Array {
  const hit = cache.get(q);
  if (hit) return hit;
  const [lo, hi, b64] = q;
  const raw = atob(b64);
  const out = new Float32Array(raw.length);
  const k = (hi - lo) / 255;
  for (let i = 0; i < raw.length; i++) out[i] = lo + raw.charCodeAt(i) * k;
  cache.set(q, out);
  return out;
}

/** The grid channel `c` of decision `d` (a static channel comes from `trace.static`). */
export function channel(trace: BrainTrace, d: DecisionThought, c: number): Float32Array {
  const q = d.grid[String(c)] ?? trace.static[String(c)];
  return q ? decode(q) : new Float32Array(trace.grid_side * trace.grid_side);
}

/** The decision in force at sim-minute t: the last one taken at or before t. */
export function decisionAt(trace: BrainTrace, t: number): number {
  const ds = trace.decisions;
  let lo = 0;
  let hi = ds.length - 1;
  if (!ds.length || t < ds[0].t) return 0;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (ds[mid].t <= t) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}

// ---------------------------------------------------------------- words

/** Mode names per unit type, in action order: contract v2/v3 `MODES` (src/contract.py). `web/src/contract.ts` still
 * mirrors the v1 window, so Brain mode keeps the v2 table here; every decision is checked against the episode's own
 * recorded mode names (`traceMatches`), so a drift shows as a mismatch instead of a wrong label. */
export const TRACE_MODES: Record<UnitThought["type"], string[]> = {
  heli: ["DROP", "REFILL", "HOLD"],
  engine: ["LINE", "ATTACK", "REFILL", "RETREAT"],
  handcrew: ["LINE", "RETREAT", "HOLD"],
  drone: ["SCAN", "HOLD", "RETURN"],
};
export const modeName = (u: { type: UnitThought["type"] }, mode: number) => TRACE_MODES[u.type]?.[mode] ?? `mode ${mode}`;

/** Channel ids → words for the screen (the observation's 14 channels, contract `Channel`). */
export const CHANNEL_WORDS: Record<string, string> = {
  burning: "Burning",
  burned: "Burned",
  wet: "Wet (water left)",
  firebreak: "Fire line",
  nonfuel: "Non-fuel",
  spread_potential: "Spread potential",
  elevation: "Elevation",
  slope: "Slope",
  value: "Value at risk",
  threat: "Threat (arrives soon)",
  heli_pos: "Helicopters",
  crew_pos: "Ground crews",
  drone_pos: "Drones",
  seen: "Seen by drones",
};
export const evidenceWord = (k: string) => CHANNEL_WORDS[k] ?? k.charAt(0).toUpperCase() + k.slice(1);

/** Sector id → "C4": columns A–H west → east, rows 1–8 north → south (row-major, like the action). */
export const sectorName = (s: number, side = 8) => `${String.fromCharCode(65 + (s % side))}${Math.floor(s / side) + 1}`;

/** Shared state between the panel (React) and the 3D overlay (useFrame): which unit is explained. */
export const brainBus: { trace: BrainTrace | null; slot: number | null; on: boolean; shift: number } = { trace: null, slot: null, on: false, shift: 0 };
// `shift`: half the panel's width in px. The 3D camera's view is moved left by it (BrainOverlay), so the point the
// camera looks at stays in the middle of the map that is still visible beside the panel.

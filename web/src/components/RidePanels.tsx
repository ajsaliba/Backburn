// Panels for the followed unit (D129): the ride-along telemetry card and the sensor camera's HUD frame.
// Both read lib/selection.ts (written by the scene each frame) when App re-renders (~10 Hz while playing).

import { useMemo } from "react";
import type { CameraBus } from "../lib/camera";
import type { EpisodeUnit } from "../lib/episode";
import { carriesWater, modeLabel, reasonLabel, statusLabel, unitShortName } from "../lib/labels";
import type { Replay } from "../lib/replay";
import { PIP, SELECTED, type CameraView, type SensorMode } from "../lib/selection";
import { IconClose } from "./icons";

const VIEWS: { id: CameraView; label: string }[] = [
  { id: "orbit", label: "Orbit" },
  { id: "chase", label: "Chase" },
  { id: "cockpit", label: "Cockpit" },
];

/** Camera buttons for the "Following" chip. */
export function ViewButtons({ bus, onChange }: { bus: CameraBus; onChange: () => void }) {
  return (
    <span className="ml-1 inline-flex">
      {VIEWS.map((v) => (
        <button
          key={v.id}
          aria-pressed={bus.view === v.id}
          className="seg h-6 px-2 text-label"
          onClick={() => {
            bus.view = v.id;
            onChange();
          }}
        >
          {v.id === "cockpit" && SELECTED.type === "crew" ? "Cab" : v.label}
        </button>
      ))}
    </span>
  );
}

/** What a unit is doing, in six classes for the activity strip (V3). From the recorded reason code (format v2); a file
 * without reasons falls back to the status. */
type Activity = "work" | "travel" | "refill" | "retreat" | "caught" | "idle";
const ACTIVITY: Record<Activity, { label: string; color: string }> = {
  work: { label: "Work", color: "var(--accent)" },
  travel: { label: "Travel", color: "var(--muted)" },
  refill: { label: "Refill", color: "var(--info)" },
  retreat: { label: "Retreat", color: "var(--warning)" },
  caught: { label: "Caught", color: "var(--danger)" },
  idle: { label: "Idle", color: "var(--line)" },
};
const ACTIVITY_ORDER: Activity[] = ["work", "travel", "refill", "retreat", "caught", "idle"];
const REASON_ACTIVITY: Record<string, Activity> = {
  cut_line: "work",
  spray: "work",
  hose: "work",
  hose_setup: "work",
  intercept: "work",
  attack_front: "work",
  scan: "work",
  refill: "refill",
  bucket_empty: "refill",
  low_fuel: "refill",
  refuel: "refill",
  retreat: "retreat",
  to_staging: "retreat",
  held_by_fire: "retreat",
  caught: "caught",
  hold: "idle",
  standby: "idle",
  no_target: "idle",
  night: "idle",
};

function activityOf(u: EpisodeUnit): Activity {
  if (u.status === "caught") return "caught";
  if (u.reason) return REASON_ACTIVITY[u.reason] ?? (u.reason.startsWith("to_") || u.reason === "crew_walking" || u.reason === "turnout" ? "travel" : "idle");
  if (u.status === "working") return "work";
  if (u.status === "traveling") return u.order[1] === "RETREAT" ? "retreat" : "travel";
  if (u.status === "refilling" || u.status === "refueling") return "refill";
  return "idle";
}

/** The unit's activity over the whole episode as runs of frames (frame i + 1 records minute i → i + 1). */
function activityRuns(replay: Replay, index: number): { from: number; to: number; a: Activity }[] {
  const runs: { from: number; to: number; a: Activity }[] = [];
  const F = replay.frames.length;
  for (let i = 0; i + 1 < F; i++) {
    const a = activityOf(replay.frames[i + 1].units[index]);
    const last = runs[runs.length - 1];
    if (last && last.a === a) last.to = i + 1;
    else runs.push({ from: i, to: i + 1, a });
  }
  return runs;
}

const clock = (min: number) => `${Math.floor(min / 60)}:${String(Math.round(min % 60)).padStart(2, "0")}`;

/** Telemetry of the followed unit: in the unit column (top right), under the sensor picture when there is one.
 * Order, status and what it is doing now (the recorded reason), the telemetry, and its activity over the episode. */
export function RideCard({ top, replay, position }: { top: number; replay: Replay; position: number }) {
  const index = SELECTED.index;
  const runs = useMemo(() => (index >= 0 ? activityRuns(replay, index) : []), [replay, index]);
  if (!SELECTED.id) return null;
  const aircraft = SELECTED.type !== "crew";
  const F = replay.frames.length;
  const present = ACTIVITY_ORDER.filter((a) => runs.some((r) => r.a === a));
  const state = SELECTED.caught ? "text-danger" : SELECTED.retreat ? "text-warning" : "text-muted";
  const doing = SELECTED.reason ? reasonLabel(SELECTED.reason) : "Not recorded";
  const cells: [string, string, string][] = [
    ["Speed", SELECTED.speedKmh.toFixed(0), "km/h"],
    aircraft ? ["Height", SELECTED.agl.toFixed(0), "m AGL"] : carriesWater(SELECTED.id) ? ["Water", SELECTED.water.toFixed(0), "L"] : ["Water", "none", ""],
    ["Heading", SELECTED.heading.toFixed(0).padStart(3, "0"), "°"],
    [SELECTED.targetRecorded ? "To target" : "To sector", SELECTED.targetRange >= 1000 ? (SELECTED.targetRange / 1000).toFixed(1) : SELECTED.targetRange.toFixed(0), SELECTED.targetRange >= 1000 ? "km" : "m"],
  ];
  return (
    <div className="glass pointer-events-none absolute z-10 px-3 py-2" style={{ right: PIP.right, top, width: PIP.width }}>
      <div className="flex items-baseline gap-2 text-label">
        <span className="font-semibold">{unitShortName(SELECTED.id)}</span>
        <span className={`ml-auto ${state} ${SELECTED.caught ? "font-semibold" : ""}`}>{SELECTED.caught ? "Caught by the fire" : SELECTED.retreat ? "Retreating" : statusLabel(SELECTED.status)}</span>
      </div>
      <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-label">
        <dt className="text-muted">Order</dt>
        <dd>
          {modeLabel(SELECTED.mode)} · sector {SELECTED.sector}
        </dd>
        <dt className="text-muted">Doing</dt>
        <dd className={SELECTED.reason ? "" : "text-muted"}>{doing}</dd>
      </dl>
      <div className="mt-1.5 grid grid-cols-4 gap-3">
        {cells.map(([k, v, u]) => (
          <div key={k}>
            <div className="text-micro text-muted">{k}</div>
            <div className="font-mono text-title text-fg">
              {v} <span className="text-micro text-muted">{u}</span>
            </div>
          </div>
        ))}
      </div>
      {runs.length > 0 && (
        <div className="mt-2">
          <svg className="block h-1.5 w-full" viewBox={`0 0 ${Math.max(1, F - 1)} 1`} preserveAspectRatio="none" role="img" aria-label="Activity over the episode">
            {runs.map((r) => (
              <rect key={r.from} x={r.from} y={0} width={r.to - r.from} height={1} style={{ fill: ACTIVITY[r.a].color }} />
            ))}
            <rect x={Math.min(Math.max(position, 0), F - 1) - 0.5} y={-0.5} width={Math.max(1, (F - 1) / 200)} height={2} style={{ fill: "var(--fg)" }} />
          </svg>
          <div className="mt-1 flex items-center gap-3 text-micro text-muted">
            <span className="font-mono">{clock(replay.frames[0].t)}</span>
            {present.map((a) => (
              <span key={a} className="inline-flex items-center gap-1">
                <span className="inline-block h-1.5 w-2.5" style={{ background: ACTIVITY[a].color }} />
                {ACTIVITY[a].label}
              </span>
            ))}
            <span className="ml-auto font-mono">{clock(replay.frames[F - 1].t)}</span>
          </div>
        </div>
      )}
    </div>
  );
}

/** HUD drawn over the sensor picture (SensorView.tsx paints the picture at the same place) + EO / IR / off buttons. */
export function SensorPanel({ mode, setMode, clock }: { mode: SensorMode; setMode: (m: SensorMode) => void; clock: string }) {
  if (!SELECTED.id || SELECTED.type === "crew") return null;
  const box = { right: PIP.right, top: PIP.top, width: PIP.width };
  if (mode === "off") {
    return (
      <button className="btn glass absolute z-10 h-8" style={{ right: PIP.right, top: PIP.top }} onClick={() => setMode("eo")}>
        Sensor view
      </button>
    );
  }
  const corner = "absolute h-4 w-4 border-sensor-ink";
  return (
    <div className="absolute z-10" style={box} data-hud>
      <div className="sensor-hud relative font-mono text-[10.5px] leading-tight" style={{ height: PIP.height }}>
        <span className={`${corner} left-2 top-2 border-l-2 border-t-2`} />
        <span className={`${corner} right-2 top-2 border-r-2 border-t-2`} />
        <span className={`${corner} bottom-2 left-2 border-b-2 border-l-2`} />
        <span className={`${corner} bottom-2 right-2 border-b-2 border-r-2`} />
        <span className="absolute left-1/2 top-1/2 h-px w-6 -translate-x-1/2 bg-sensor-ink" />
        <span className="absolute left-1/2 top-1/2 h-6 w-px -translate-y-1/2 bg-sensor-ink" />
        <div className="absolute left-4 top-3.5">
          <span className="text-sensor-rec">●</span> REC · {unitShortName(SELECTED.id).toUpperCase()}
          <div>{mode === "ir" ? "IR · IRONBOW" : "EO · DAY"}</div>
        </div>
        <div className="absolute right-4 top-3.5 text-right">
          {clock}
          <div>{modeLabel(SELECTED.mode).toUpperCase()}</div>
        </div>
        <div className="absolute bottom-3.5 left-4">
          ALT {SELECTED.agl.toFixed(0)} M AGL
          <div>GS {SELECTED.speedKmh.toFixed(0)} KM/H</div>
          <div>HDG {SELECTED.heading.toFixed(0).padStart(3, "0")}°</div>
        </div>
        <div className="absolute bottom-3.5 right-4 text-right">
          TGT SECTOR {SELECTED.sector}
          <div>RNG {SELECTED.targetRange.toFixed(0)} M</div>
        </div>
      </div>
      <div className="glass mt-1 flex items-center gap-1 px-1.5 py-1 text-[11.5px]">
        <span className="mr-auto px-1 text-muted">{unitShortName(SELECTED.id)} camera · aimed at its ordered sector</span>
        {(["eo", "ir"] as const).map((m) => (
          <button key={m} className={`px-2 py-0.5 uppercase ${mode === m ? "font-medium text-accent-ink" : "text-muted hover:text-fg"}`} onClick={() => setMode(m)}>
            {m}
          </button>
        ))}
        <button className="inline-flex h-6 w-6 items-center justify-center text-muted hover:text-fg" aria-label="Close sensor view" onClick={() => setMode("off")}>
          <IconClose size={12} />
        </button>
      </div>
    </div>
  );
}

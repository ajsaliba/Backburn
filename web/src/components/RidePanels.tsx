// Panels for the followed unit (D129): the ride-along telemetry card and the sensor camera's HUD frame.
// Both read lib/selection.ts (written by the scene each frame) when App re-renders (~10 Hz while playing).

import type { CameraBus } from "../lib/camera";
import { carriesWater, modeLabel, unitShortName } from "../lib/labels";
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

/** Telemetry of the followed unit: in the unit column (top right), under the sensor picture when there is one. */
export function RideCard({ top }: { top: number }) {
  if (!SELECTED.id) return null;
  const aircraft = SELECTED.type !== "crew";
  const cells: [string, string, string][] = [
    ["Speed", SELECTED.speedKmh.toFixed(0), "km/h"],
    aircraft ? ["Height", SELECTED.agl.toFixed(0), "m AGL"] : carriesWater(SELECTED.id) ? ["Water", SELECTED.water.toFixed(0), "L"] : ["Water", "none", "hand tools"],
    ["Heading", SELECTED.heading.toFixed(0).padStart(3, "0"), "°"],
    ["To target", SELECTED.targetRange >= 1000 ? (SELECTED.targetRange / 1000).toFixed(1) : SELECTED.targetRange.toFixed(0), SELECTED.targetRange >= 1000 ? "km" : "m"],
  ];
  return (
    <div className="glass pointer-events-none absolute z-10 px-3 py-2" style={{ right: PIP.right, top, width: PIP.width }}>
      <div className="flex items-center gap-2 text-label">
        <span className="font-semibold">{unitShortName(SELECTED.id)}</span>
        <span className="text-muted">
          {modeLabel(SELECTED.mode)} · sector {SELECTED.sector} · {SELECTED.status}
        </span>
      </div>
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

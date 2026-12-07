// Live mode start form (VIEWER_PLAN V1; in the console's Live panel since V1.5): tile, commander, seed and the START HOUR.
//
// The values go into the page address (?live=1&tile=…&policy=…&seed=…&hour=…) and the page reloads: the same deep
// link works for a demo and for a test, and a reload always starts a clean session (the live server runs one at a
// time). The hour is sent to `POST /api/live` (D171); empty = the hour the scenario sampler draws. The full demo
// panel (map picker, click to ignite, wind) is batch V5. Tile picker (V2.5): the train + val tiles grouped by
// governorate and type, each named by its nearest place and caza (public/data/tiles.json, scripts/tile_profiles.py);
// "Other…" keeps typing an id possible.

import { useEffect, useMemo, useState } from "react";
import { listTiles, type MapFile, type TileProfile } from "../lib/data";
import { adminShort, tileOf } from "../lib/labels";
import type { Replay } from "../lib/replay";

const POLICIES: [string, string][] = [
  ["nearest", "Nearest flames"],
  ["line_ahead", "Line ahead"],
  ["random", "Random"],
  ["do_nothing", "Do nothing"],
  // Trained commanders (D245): names the live server maps to model files; L1 is replay-only.
  ["U1b", "U1b (trained, unit-centric)"],
  ["lab_ppo", "Lab PPO (trained 72 h)"],
];

export default function LiveBar({ params }: { params: URLSearchParams }) {
  const [tile, setTile] = useState(params.get("tile") ?? "");
  const [tiles, setTiles] = useState<TileProfile[] | null>(null);
  const [typed, setTyped] = useState(false); // "Other…": type a tile id
  useEffect(() => {
    listTiles()
      .then(setTiles)
      .catch(() => setTiles([])); // no tiles.json: the text field only
  }, []);
  // Governorate → type → tiles, both sorted by name; a tile without a governorate goes under "Other region".
  const groups = useMemo(() => {
    const out = new Map<string, TileProfile[]>();
    for (const t of tiles ?? []) {
      const key = `${adminShort(t.governorate) || "Other region"} · ${t.type}`;
      out.set(key, [...(out.get(key) ?? []), t]);
    }
    return [...out].sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => [k, v.sort((a, b) => (a.place || a.caza).localeCompare(b.place || b.caza))] as const);
  }, [tiles]);
  const known = (tiles ?? []).some((t) => t.tile_id === tile);
  const label = (t: TileProfile) => [t.place || "No named place", adminShort(t.caza), `${Math.round(t.landcover_pct.tree ?? 0)} % forest`, `${t.elevation_m.p2}–${t.elevation_m.p98} m`].filter(Boolean).join(" · ");
  const [policy, setPolicy] = useState(params.get("policy") ?? "nearest");
  const [seed, setSeed] = useState(params.get("seed") ?? "0");
  const [hour, setHour] = useState(params.get("hour") ?? "");
  const field = "h-8 w-full border border-line bg-transparent px-2 font-mono text-body text-fg placeholder:text-faint focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-accent/60";
  const row = "flex flex-col gap-1 text-label text-muted";
  return (
    <form
      className="flex flex-col gap-3"
      aria-label="Live episode"
      onSubmit={(e) => {
        e.preventDefault();
        const next = new URLSearchParams(params);
        next.set("live", "1");
        next.set("setup", "1"); // V5 (D197): explore the map and place the ignition first
        next.delete("ign");
        next.delete("wind");
        next.set("policy", policy);
        next.set("seed", seed || "0");
        tile ? next.set("tile", tile.trim()) : next.delete("tile");
        hour !== "" ? next.set("hour", hour) : next.delete("hour");
        next.delete("run");
        next.delete("t");
        window.location.search = next.toString();
      }}
    >
      <label className={row}>
        Tile
        {tiles && tiles.length > 0 && !typed && (tile === "" || known) ? (
          <select
            className={field}
            value={tile}
            onChange={(e) => (e.target.value === "__other" ? (setTyped(true), setTile("")) : setTile(e.target.value))}
          >
            <option value="">Sampled by the simulator</option>
            {groups.map(([group, list]) => (
              <optgroup key={group} label={group}>
                {list.map((t) => (
                  <option key={t.tile_id} value={t.tile_id}>
                    {label(t)}
                  </option>
                ))}
              </optgroup>
            ))}
            <option value="__other">Other… (type a tile id)</option>
          </select>
        ) : (
          <input className={field} value={tile} placeholder="sampled by the simulator" onChange={(e) => setTile(e.target.value)} />
        )}
      </label>
      <label className={row}>
        Commander
        <select className={field} value={policy} onChange={(e) => setPolicy(e.target.value)}>
          {POLICIES.map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <div className="grid grid-cols-2 gap-3">
        <label className={row}>
          Seed
          <input className={field} type="number" min={0} step={1} value={seed} onChange={(e) => setSeed(e.target.value)} />
        </label>
        <label className={row}>
          Start hour (local)
          <input className={field} type="number" min={0} max={23.5} step={0.5} value={hour} placeholder="sampled" onChange={(e) => setHour(e.target.value)} />
        </label>
      </div>
      <button className="btn-primary justify-center" type="submit">
        Open the map
      </button>
    </form>
  );
}

// ---------------------------------------------------------------- V5 live setup + wind shift (D197)

const LANDCOVER: Record<number, string> = { 10: "forest", 20: "shrubland", 30: "grassland", 40: "farmland", 50: "built-up", 60: "bare ground", 80: "water" };
const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const field = "h-8 w-full border border-line bg-transparent px-2 font-mono text-body text-fg focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-accent/60";
const row = "flex flex-col gap-1 text-label text-muted";

/** A small dial: the arrow points where the wind blows TO (from `dir`), like the HUD's wind dial. */
function WindArrow({ dir }: { dir: number }) {
  return (
    <svg width="34" height="34" viewBox="-23 -23 46 46" aria-hidden>
      <circle r="20" fill="none" stroke="var(--line)" />
      <text y="-9" textAnchor="middle" fontSize="9" fontWeight="600" fill="var(--muted)">
        N
      </text>
      <g transform={`rotate(${dir + 180})`}>
        <line y1="11" y2="-10" stroke="var(--info)" strokeWidth="2.6" strokeLinecap="round" />
        <polygon points="0,-15 -5,-7 5,-7" fill="var(--info)" />
      </g>
    </svg>
  );
}

/** Wind speed (km/h) + direction FROM (degrees, with compass buttons). Shared by the setup and the wind shift. */
function WindFields({ kmh, setKmh, dir, setDir }: { kmh: string; setKmh: (v: string) => void; dir: number; setDir: (v: number) => void }) {
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-3">
        <label className={row}>
          Wind (km/h)
          <input className={field} type="number" min={0} max={140} step={1} value={kmh} onChange={(e) => setKmh(e.target.value)} />
        </label>
        <label className={row}>
          From (°)
          <input className={field} type="number" min={0} max={359} step={5} value={Math.round(dir)} onChange={(e) => setDir(((Number(e.target.value) % 360) + 360) % 360)} />
        </label>
        <WindArrow dir={dir} />
      </div>
      <div className="flex flex-wrap gap-1" role="group" aria-label="Wind from">
        {COMPASS.map((c, i) => (
          <button key={c} type="button" className={`btn h-7 min-w-9 justify-center px-2 ${Math.round(dir) === i * 45 ? "text-accent-ink" : ""}`} onClick={() => setDir(i * 45)}>
            {c}
          </button>
        ))}
      </div>
    </div>
  );
}

/**
 * The setup view's form (V5, D197): the map on screen is the window the run will use (frame 0 from the simulator).
 * A click on the map places the ignition (only on a cell that can burn); wind, start hour and commander, then Start:
 * the page reopens as a live run with ?ign=row,col&wind=m/s,deg (same tile and seed = same window).
 */
export function LiveSetup({ params, replay, map, pick }: { params: URLSearchParams; replay: Replay; map: MapFile; pick: { x: number; y: number } | null }) {
  const n = Math.round(Math.sqrt(map.layers.fuel.length));
  const cellM = map.cell_m;
  const cell = pick ? { r: Math.floor(pick.y / cellM), c: Math.floor(pick.x / cellM) } : null;
  const inside = cell && cell.r >= 0 && cell.c >= 0 && cell.r < n && cell.c < n;
  const i = inside ? cell!.r * n + cell!.c : -1;
  const burns = i >= 0 && map.layers.fuel[i] >= 0;
  const w0 = replay.frames[0].wind;
  const [kmh, setKmh] = useState(String(Math.round(w0.speed * 3.6)));
  const [dir, setDir] = useState(Math.round(w0.dir));
  const [hour, setHour] = useState(params.get("hour") ?? String(Math.round(replay.startHour * 2) / 2));
  const [policy, setPolicy] = useState(params.get("policy") ?? "nearest");
  const start = () => {
    if (!burns || !cell) return;
    const next = new URLSearchParams(params);
    next.delete("setup");
    next.set("tile", String(replay.header.tileId ?? tileOf(map.id)));
    next.set("policy", policy);
    next.set("hour", hour);
    next.set("ign", `${cell.r},${cell.c}`);
    next.set("wind", `${(Number(kmh) / 3.6).toFixed(2)},${Math.round(dir)}`);
    window.location.search = next.toString();
  };
  return (
    <div className="flex flex-col gap-4 pt-1">
      <p className="text-label leading-relaxed text-muted">
        This is the map the simulator will run. Explore it freely, then click where the fire starts. Nothing is simulated yet.
      </p>
      <div className="border-t border-line-soft pt-3">
        <div className="text-label text-muted">Ignition</div>
        <div className={`text-body ${!pick ? "text-muted" : burns ? "text-fg" : "text-danger"}`} role="status">
          {!pick
            ? "Click the map to place it"
            : !inside
              ? "Outside the simulated area: click inside the map window"
              : burns
                ? `Cell ${cell!.r}, ${cell!.c} · ${LANDCOVER[map.layers.landcover[i]] ?? "vegetation"} · ${Math.round(map.layers.elevation?.[i] ?? 0)} m`
                : "That cell cannot burn (water, rock, road or bare ground): pick another"}
        </div>
      </div>
      <WindFields kmh={kmh} setKmh={setKmh} dir={dir} setDir={setDir} />
      <div className="grid grid-cols-2 gap-3">
        <label className={row}>
          Start hour (local)
          <input className={field} type="number" min={0} max={23.5} step={0.5} value={hour} onChange={(e) => setHour(e.target.value)} />
        </label>
        <label className={row}>
          Commander
          <select className={field} value={policy} onChange={(e) => setPolicy(e.target.value)}>
            {POLICIES.map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <button className="btn-primary justify-center disabled:opacity-40" type="button" disabled={!burns} onClick={start}>
        Start the fire
      </button>
    </div>
  );
}

/** During a live run: change the wind now (the simulator applies it in the next sim-minute and records the shift). */
export function WindShift({ windShift, replay }: { windShift: (speed: number, dir: number) => Promise<void>; replay: Replay }) {
  const w = replay.frames[replay.frames.length - 1].wind;
  const [kmh, setKmh] = useState(String(Math.round(w.speed * 3.6)));
  const [dir, setDir] = useState(Math.round((w.dir + 90) % 360));
  const [note, setNote] = useState("");
  return (
    <div className="flex flex-col gap-3 border-b border-line-soft pb-4">
      <div className="text-body font-medium text-fg">Wind shift</div>
      <WindFields kmh={kmh} setKmh={setKmh} dir={dir} setDir={setDir} />
      <button
        className="btn justify-center"
        type="button"
        onClick={() =>
          windShift(Number(kmh) / 3.6, dir)
            .then(() => setNote(`Sent: ${kmh} km/h from ${COMPASS[Math.round(dir / 45) % 8]} from the next minute.`))
            .catch((e) => setNote(String(e)))
        }
      >
        Shift the wind now
      </button>
      {note && (
        <p className="text-micro text-muted" role="status">
          {note}
        </p>
      )}
    </div>
  );
}

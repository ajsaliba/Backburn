// Live mode start form (VIEWER_PLAN V1; in the console's Live panel since V1.5): tile, commander, seed and the START HOUR.
//
// The values go into the page address (?live=1&tile=…&policy=…&seed=…&hour=…) and the page reloads: the same deep
// link works for a demo and for a test, and a reload always starts a clean session (the live server runs one at a
// time). The hour is sent to `POST /api/live` (D171); empty = the hour the scenario sampler draws. The full demo
// panel (map picker, click to ignite, wind) is batch V5. Tile picker (V2.5): the train + val tiles grouped by
// governorate and type, each named by its nearest place and caza (public/data/tiles.json, scripts/tile_profiles.py);
// "Other…" keeps typing an id possible.

import { useEffect, useMemo, useState } from "react";
import { listTiles, type TileProfile } from "../lib/data";
import { adminShort } from "../lib/labels";

const POLICIES: [string, string][] = [
  ["nearest", "Nearest flames"],
  ["line_ahead", "Line ahead"],
  ["random", "Random"],
  ["do_nothing", "Do nothing"],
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
        Start live run
      </button>
    </form>
  );
}

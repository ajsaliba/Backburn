// Live mode start form (VIEWER_PLAN V1; in the console's Live panel since V1.5): tile, commander, seed and the START HOUR.
//
// The values go into the page address (?live=1&tile=…&policy=…&seed=…&hour=…) and the page reloads: the same deep
// link works for a demo and for a test, and a reload always starts a clean session (the live server runs one at a
// time). The hour is sent to `POST /api/live` (D171); empty = the hour the scenario sampler draws. The full demo
// panel (map picker, click to ignite, wind) is batch V5.

import { useState } from "react";

const POLICIES: [string, string][] = [
  ["nearest", "Nearest flames"],
  ["line_ahead", "Line ahead"],
  ["random", "Random"],
  ["do_nothing", "Do nothing"],
];

export default function LiveBar({ params }: { params: URLSearchParams }) {
  const [tile, setTile] = useState(params.get("tile") ?? "");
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
        <input className={field} value={tile} placeholder="sampled by the simulator" onChange={(e) => setTile(e.target.value)} />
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

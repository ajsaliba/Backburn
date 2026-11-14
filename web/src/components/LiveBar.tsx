// Live mode start form (VIEWER_PLAN V1): tile, commander, seed and the START HOUR of a live episode.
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
  const field = "h-8 border border-line bg-transparent px-2 font-mono text-[12.5px] text-fg focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-accent/60";
  return (
    <form
      className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-muted"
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
      <label className="flex items-center gap-1.5">
        Tile
        <input className={`${field} w-28`} value={tile} placeholder="sampled" onChange={(e) => setTile(e.target.value)} />
      </label>
      <label className="flex items-center gap-1.5">
        Commander
        <select className={field} value={policy} onChange={(e) => setPolicy(e.target.value)}>
          {POLICIES.map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-1.5">
        Seed
        <input className={`${field} w-16`} type="number" min={0} step={1} value={seed} onChange={(e) => setSeed(e.target.value)} />
      </label>
      <label className="flex items-center gap-1.5">
        Start hour
        <input className={`${field} w-20`} type="number" min={0} max={23.5} step={0.5} value={hour} placeholder="sampled" onChange={(e) => setHour(e.target.value)} />
      </label>
      <button className="btn-primary h-8" type="submit">
        Start
      </button>
    </form>
  );
}

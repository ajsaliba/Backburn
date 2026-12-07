// Human words for the identifiers in the data files (policy, tile and map ids, moisture class, unit modes).
// The files keep their ids (they are the contract and the experiment keys); only what is shown on screen changes.
// Unknown ids fall back to `humanize` ("head_fire_first" → "Head fire first"), so a new policy or tile still reads well.

/** "very_dry" → "Very dry" (underscores to spaces, first letter capital, the rest as written). */
export function humanize(id: string): string {
  const words = id.replace(/[_-]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Dispatch policies (src/baselines/simple.py POLICIES and the later baselines / the RL commander). */
const POLICY: Record<string, string> = {
  do_nothing: "Do nothing",
  random: "Random",
  nearest: "Nearest flames",
  nearest_flames: "Nearest flames",
  head_fire_first: "Head fire first",
  protect_assets: "Protect assets",
  ppo: "PPO commander",
  // the two RL versions (same names as Brain mode, lib/brain.ts VERSIONS) and the final lookahead commander
  U1b: "Fine-tuned (U1b)",
  lab_ppo: "Original PPO (72 h)",
  lookahead: "L1 lookahead (final)",
  L1: "L1 lookahead (final)",
};
// "<policy>_demo1207": the demo replays' run names (2026-12-07) name the same policy
export const policyLabel = (id: string) => { const base = id.replace(/_demo\d+$/, ""); return POLICY[base] ?? humanize(base); };

/** Named tiles (configs/tiles.yaml) and the direction-check maps (scripts/realism_audit.py). */
const TILE: Record<string, string> = {
  chouf_01: "Chouf",
  akkar_01: "Akkar",
  bentael_01: "Bentael",
  synthetic_wind_from_w: "Wind from the west",
  synthetic_slope_ne: "Slope to the north-east",
};

/** A map id is a tile id plus the episode window: "chouf_01_r10c24k1" = tile chouf_01, window at row 10, col 24, turned once. */
// window suffix (`_r167c152k0`) or, for a frozen-fire replay, the fire id after the tile (`bentael_01_val_bentael_01_28_v2`)
export const tileOf = (mapId: string) => mapId.replace(/_r\d+c\d+k\d+f?$/, "").replace(/_(val|train)_\w+_v\d+$/, "");

/** The tile catalogue (public/data/tiles.json, D189: nearest OpenStreetMap place + caza + governorate per tile), filled
 * once at start-up by App.tsx (`registerTiles`). Until it arrives, and for tiles it does not list (the frozen test tiles
 * are left out of it), the names below are used. No raw tile id ("bank_28") is ever shown (2026-11-16). */
const CATALOG = new Map<string, { place: string; caza: string; governorate: string }>();
export function registerTiles(tiles: { tile_id: string; place: string; caza: string; governorate: string }[]) {
  for (const t of tiles) CATALOG.set(t.tile_id, { place: t.place, caza: t.caza, governorate: t.governorate });
}
/** "Chouf District" → "Chouf", "Mount Lebanon Governorate" → "Mount Lebanon". */
export const adminShort = (name: string) => name.replace(/\s+(District|Governorate|Caza|Qada)$/i, "").trim();

/** A tile in words: "Kfar Nabrakh, Chouf" (catalogue place, caza); the direction checks by what they test. */
export function tileName(tile: string): string {
  const t = CATALOG.get(tile);
  if (t) {
    const area = adminShort(t.caza || t.governorate);
    return t.place ? (area ? `${t.place}, ${area}` : t.place) : area || "Lebanon";
  }
  if (TILE[tile]) return TILE[tile];
  if (/^bank_\d+$/.test(tile)) return "Unnamed tile"; // not in the catalogue: never the raw id
  return humanize(tile.replace(/_0*(\d+)$/, " $1"));
}

/** The tile's governorate ("Mount Lebanon"), "" when the catalogue does not list it. */
export const tileArea = (tile: string) => adminShort(CATALOG.get(tile)?.governorate ?? "");

/** "chouf_01_r10c24k1" → "Kfar Nabrakh, Chouf" (the tile's catalogue name). */
export const mapLabel = (mapId: string): string => tileName(tileOf(mapId));

/** The map's name for headings: the same catalogue name as the episode list (one name per place everywhere). */
export const mapTitle = (map: { id: string; name: string }) => mapLabel(map.id);

/** Synthetic maps are the direction checks (REALISM_BRIEF A1), not real terrain. */
export const isSynthetic = (mapId: string) => tileOf(mapId).startsWith("synthetic");

/** Unit modes as words (contract names DROP, LINE, ...). */
const MODE: Record<string, string> = {
  DROP: "Drop",
  REFILL: "Refill",
  HOLD: "Hold",
  LINE: "Cut line",
  ATTACK: "Attack",
  RETREAT: "Retreat",
  SCAN: "Scan",
  RETURN: "Return",
};
export const modeLabel = (mode: string) => MODE[mode] ?? humanize(mode.toLowerCase());

/** Unit statuses as words: the 5 of today's files and the 9 of format v2 (the file's `statuses` list decides). */
const STATUS: Record<string, string> = {
  idle: "Idle",
  waiting: "Waiting",
  traveling: "Traveling",
  working: "Working",
  refilling: "Refilling",
  refueling: "Refueling",
  retreating: "Retreating",
  grounded: "Grounded",
  caught: "Caught",
};
export const statusLabel = (status: string) => STATUS[status] ?? humanize(status);

/** How an episode ended (format v2 `ending.reason`, D104), as a heading and one line. */
export const ENDING: Record<string, { title: string; line: string }> = {
  fire_out: { title: "Fire out", line: "No cell is burning any more." },
  escaped: { title: "Fire escaped", line: "The fire reached the window border: the initial attack failed (D104)." },
  time_limit: { title: "Time limit", line: "Six hours passed with the fire still burning." },
  stopped: { title: "Recording stopped", line: "This short check run was stopped before the episode ended." },
};

/** Script reason codes ("intercept", "refuel", "retreat: fire 2 cells") as words: underscores to spaces, first capital. */
export const reasonLabel = (reason: string) => humanize(reason);

/** "heli_1" → "Heli 1", "crew_2" → "Crew 2", "handcrew_3" → "Hand crew 3". */
export const unitShortName = (id: string) => humanize(id.replace(/^handcrew/, "hand_crew"));

/** The roster's long names, from the id: a hand crew is drawn like an engine crew (D140) but is not one. */
const UNIT_KIND: Record<string, string> = { heli: "Helicopter", engine: "Engine crew", crew: "Engine crew", handcrew: "Hand crew", drone: "Drone" };
export function unitFullName(id: string): string {
  const [kind, number] = id.split("_");
  return `${UNIT_KIND[kind] ?? humanize(kind)} ${number}`;
}

/** Does this unit carry water? A hand crew has none (D140), a drone has none: no "0 L" on the screen. */
export const carriesWater = (id: string) => !/^(handcrew|drone)/.test(id);

/** Hectares with one decimal and a thousands separator: 1485.19 → "1,485.2 ha". */
export const hectares = (ha: number) => `${ha.toLocaleString("en-US", { maximumFractionDigits: 1, minimumFractionDigits: 1 })} ha`;

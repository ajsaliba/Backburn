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
};
export const policyLabel = (id: string) => POLICY[id] ?? humanize(id);

/** Named tiles (configs/tiles.yaml) and the direction-check maps (scripts/realism_audit.py). */
const TILE: Record<string, string> = {
  chouf_01: "Chouf",
  akkar_01: "Akkar",
  bentael_01: "Bentael",
  synthetic_wind_from_w: "Wind from the west",
  synthetic_slope_ne: "Slope to the north-east",
};

/** A map id is a tile id plus the episode window: "chouf_01_r10c24k1" = tile chouf_01, window at row 10, col 24, turned once. */
export const tileOf = (mapId: string) => mapId.replace(/_r\d+c\d+k\d+f?$/, "");

/** "chouf_01_r10c24k1" → "Chouf"; "bank_28_r80c70k2" → "Tile bank 28"; unknown → humanized. */
export function mapLabel(mapId: string): string {
  const tile = tileOf(mapId);
  if (TILE[tile]) return TILE[tile];
  const bank = tile.match(/^bank_(\d+)$/);
  if (bank) return `Tile bank ${Number(bank[1])}`;
  return humanize(tile.replace(/_0*(\d+)$/, " $1"));
}

/** The map's own name for headings, unless it carries a raw id (bank tiles: "Lebanon tile bank bank_28"). */
export const mapTitle = (map: { id: string; name: string }) => (map.name && !/[a-z]_\d|_[a-z]/i.test(map.name) ? map.name : mapLabel(map.id));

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

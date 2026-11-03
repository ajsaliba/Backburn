// Fire timing per cell for the continuous fire front (VIEWER_BRIEF V5, REALISM_BRIEF Part C).
//
// Episode frames come every sim-minute, so the minute each cell ignited and the minute it stopped burning can be read
// straight from the diffs — no episode-format change. With them the viewer knows, for any (fractional) time:
//   flaming      ignited less than its flaming time ago (configs/fire.yaml burn_minutes: grass 2, shrub 8,
//                forest 20, village 30 min) → tall flames, bright glow;
//   smouldering  still BURNING after that (the D2 rule keeps edge cells alive while a slow front is advancing,
//                REALISM audit A2) → embers, no tall flames;
//   burned       stopped burning → char, then ash.
// Since D123 the map file carries the simulator's own flaming minutes per cell (layer `flaming_min`, written by
// WildfireEnv.map_json), and Replay uses them. FLAMING_MIN below is only the fallback for older map files: it mirrors
// configs/fire.yaml `burn_minutes` (by land cover → fuel category, configs/tiles.yaml).

/** Flaming minutes by ESA WorldCover land-cover code (tree → forest, shrub, grass, crop → grass FM1, built → village). */
export const FLAMING_MIN: Record<number, number> = { 10: 20, 20: 8, 30: 2, 40: 2, 50: 30 };
const DEFAULT_FLAMING_MIN = 8;

export const flamingMinutes = (landcover: number) => FLAMING_MIN[landcover] ?? DEFAULT_FLAMING_MIN;

/** Value used for "never ignites" when no burned neighbour gives a better one (minutes; fits a half float). */
export const NEVER = 10000;

// Colour palette for land cover (ESA WorldCover codes) and fire states. RGB 0–255.

export const LANDCOVER_RGB: Record<number, [number, number, number]> = {
  // Dry Lebanese summer (D128): golden grass, olive maquis, pale limestone; the forest floor stays dark.
  10: [70, 88, 50], // tree — forest floor under pine/oak
  20: [150, 142, 92], // shrubland (maquis), with dark bushes drawn on it (lib/patch.ts)
  30: [210, 186, 140], // grassland — dry summer grass
  40: [192, 162, 118], // cropland — terraces, ploughed soil
  50: [184, 172, 154], // built-up (houses drawn on top)
  60: [200, 184, 158], // bare / rock
  70: [235, 235, 240], // snow
  80: [52, 104, 160], // water
  90: [80, 120, 110], // wetland
};

export const LANDCOVER_NAMES: Record<number, string> = {
  10: "forest",
  20: "maquis",
  30: "grass",
  40: "farmland",
  50: "village",
  60: "bare rock",
  70: "snow",
  80: "water",
  90: "wetland",
};

export const STATE_RGB: Record<string, [number, number, number] | null> = {
  UNBURNED: null, // keep the land-cover colour
  BURNING: [120, 40, 12], // scorched, glowing (the glow comes from the emissive map + flames)
  BURNED: [38, 34, 31], // charcoal and ash
  WET: [60, 110, 170],
  FIREBREAK: [122, 86, 54], // scraped bare soil
  NONFUEL: null,
};

export const UNIT_COLORS = { heli: "#f2c94c", crew: "#e85d3a", drone: "#56ccf2" } as const;

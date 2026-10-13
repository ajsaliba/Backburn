// Colour palette for land cover (ESA WorldCover codes) and fire states. RGB 0–255.

export const LANDCOVER_RGB: Record<number, [number, number, number]> = {
  10: [62, 92, 48], // tree — dark pine/oak green
  20: [112, 118, 64], // shrubland (maquis)
  30: [172, 160, 112], // grassland — dry summer grass
  40: [160, 132, 92], // cropland — terraces, ploughed soil
  50: [168, 156, 140], // built-up (houses drawn on top)
  60: [170, 158, 138], // bare / rock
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

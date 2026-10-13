// Colour palette for land cover (ESA WorldCover codes) and fire states. RGB 0–255.

export const LANDCOVER_RGB: Record<number, [number, number, number]> = {
  10: [58, 96, 52], // tree — dark pine green
  20: [118, 128, 62], // shrubland (maquis)
  30: [196, 184, 112], // grassland — dry summer grass
  40: [204, 160, 96], // cropland
  50: [176, 160, 150], // built-up (houses drawn on top)
  60: [170, 156, 136], // bare / rock
  70: [235, 235, 240], // snow
  80: [52, 104, 160], // water
  90: [80, 120, 110], // wetland
};

export const STATE_RGB: Record<string, [number, number, number] | null> = {
  UNBURNED: null, // keep the land-cover colour
  BURNING: [255, 96, 16],
  BURNED: [34, 30, 28],
  WET: [70, 130, 210],
  FIREBREAK: [128, 88, 52],
  NONFUEL: null,
};

export const UNIT_COLORS = { heli: "#f2c94c", crew: "#e85d3a", drone: "#56ccf2" } as const;

// The satellite picture of a map (viewer batch V2b, D181): a Sentinel-2 true-colour mosaic, 10 m per pixel, already
// re-projected into the map's grid by scripts/add_viewer_imagery.py. It covers the episode window and one window's
// width around it. The ground texture takes its base colour from it (lib/patch.ts), so the land looks like the real
// place and no 30 m land-cover square shows. Visual only. A map without a picture (the synthetic maps, or a missing
// file) keeps the procedural colours.
//
// Source and licence are in web/ASSETS.md and in the picture's .json (shown in the Help dialog).

const DIR = `${import.meta.env.BASE_URL}data/imagery`;

export interface Imagery {
  x0: number; // episode metres of the picture's top-left corner
  y0: number;
  sizeM: number; // its side in metres
  px: number; // its side in pixels
  data: Uint8ClampedArray; // RGBA rows, top row = north
  source: string;
  licence: string;
}

/** Load the picture of a map, or null when there is none. */
export async function loadImagery(mapId: string): Promise<Imagery | null> {
  try {
    const res = await fetch(`${DIR}/${mapId}.json`);
    if (!res.ok) return null;
    const meta = (await res.json()) as { file: string; x0: number; y0: number; size_m: number; pixels: number; source: string; licence: string };
    const image = new Image();
    image.src = `${DIR}/${meta.file}`;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = meta.pixels;
    const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
    ctx.drawImage(image, 0, 0, meta.pixels, meta.pixels);
    return { x0: meta.x0, y0: meta.y0, sizeM: meta.size_m, px: meta.pixels, data: ctx.getImageData(0, 0, meta.pixels, meta.pixels).data, source: meta.source, licence: meta.licence };
  } catch {
    return null; // no picture: the procedural ground is drawn
  }
}

/** Is (x, y) (episode metres) inside the picture, at least `margin` metres from its edge? */
export const inImagery = (im: Imagery, x: number, y: number, margin = 0) =>
  x >= im.x0 + margin && y >= im.y0 + margin && x < im.x0 + im.sizeM - margin && y < im.y0 + im.sizeM - margin;

/** Colour of the picture at (x, y), bilinear between its pixels, written to out[0..2] (0–255). */
export function sampleImagery(im: Imagery, x: number, y: number, out: number[]): void {
  const k = im.px / im.sizeM;
  const fx = Math.min(Math.max((x - im.x0) * k - 0.5, 0), im.px - 1.001);
  const fy = Math.min(Math.max((y - im.y0) * k - 0.5, 0), im.px - 1.001);
  const c = Math.floor(fx);
  const r = Math.floor(fy);
  const u = fx - c;
  const v = fy - r;
  const i = 4 * (r * im.px + c);
  const j = i + 4 * im.px;
  const d = im.data;
  for (let b = 0; b < 3; b++) {
    const top = d[i + b] + (d[i + 4 + b] - d[i + b]) * u;
    const bottom = d[j + b] + (d[j + 4 + b] - d[j + b]) * u;
    out[b] = top + (bottom - top) * v;
  }
}

/** The picture of the map on screen (Scene.tsx sets it before the terrain is built; null = procedural colours). */
export const IMAGERY: { current: Imagery | null } = { current: null };

// How the picture's colours are used (🔴 chosen by eye, V2b): the mosaic is dark and saturated, so it is lifted a
// little; near the picture's edge it fades into the procedural land over EDGE_BLEND_M.
export const IMAGERY_GAIN = 1.22;
export const IMAGERY_EDGE_BLEND_M = 900;

/** 0 outside the picture … 1 well inside it (the weight of the picture's colour at (x, y)). */
export function imageryWeight(im: Imagery, x: number, y: number): number {
  const d = Math.min(x - im.x0, y - im.y0, im.x0 + im.sizeM - x, im.y0 + im.sizeM - y);
  return Math.min(1, Math.max(0, d / IMAGERY_EDGE_BLEND_M));
}

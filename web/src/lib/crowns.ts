// Where the drawn trees stand, per cell (V4, D195): Vegetation writes it once per map, Fire reads it to put crown
// flames on the tree models of a flaming forest cell instead of on the bare ground. Purely visual.

/** Per cell: x, ground y, z, trunk height (m), repeated, in world metres. */
export const CROWNS: { byCell: Map<number, number[]>; version: number } = { byCell: new Map(), version: 0 };

export function setCrowns(byCell: Map<number, number[]>) {
  CROWNS.byCell = byCell;
  CROWNS.version++;
}

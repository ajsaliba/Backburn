"""Download the viewer's ground detail textures from Poly Haven (viewer batch V2c, D180).

    uv run --no-sync python scripts/add_viewer_ground_textures.py            # uses data/raw/polyhaven/ if present
    uv run --no-sync python scripts/add_viewer_ground_textures.py --refresh  # download again

Five tiling ground materials, each a colour map and a normal map (OpenGL convention), taken at 1k from Poly Haven
(https://polyhaven.com, licence CC0: no credit needed, we credit anyway in web/ASSETS.md) and stored at 512 px in

    web/public/textures/ground/<layer>_color.jpg
    web/public/textures/ground/<layer>_normal.jpg

512 px is enough: a tile covers about 7 m of ground and the camera never comes closer than 30 m. The viewer blends
them by land cover (web/src/lib/groundMaterial.ts). Visual only: the simulator never reads them.
The raw downloads are cached in data/raw/polyhaven/ (gitignored).
"""

from __future__ import annotations

import argparse
import io
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "public" / "textures" / "ground"
CACHE = ROOT / "data" / "raw" / "polyhaven"
URL = "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/{id}/{id}_{kind}_1k.jpg"
USER_AGENT = "backburn-viewer-textures/1.0 (open-source project, https://github.com/ajsaliba/Backburn; ten files once)"
SIZE_PX = 512
# layer name in the viewer -> Poly Haven asset id (the order is the layer order in groundMaterial.ts)
LAYERS = {
    "grass": "withered_grass",  # dry summer grass
    "litter": "forrest_sand_01",  # pine needles and twigs on sandy soil
    "soil": "red_dirt_mud_01",  # terra rossa, the red soil of terraces and fields
    "stony": "dry_ground_rocks",  # dry stony ground under maquis
    "rock": "rocks_ground_05",  # pale limestone
}


def fetch(asset: str, kind: str, refresh: bool) -> Image.Image:
    """One 1k map of an asset (kind: diff or nor_gl), from the cache or the Poly Haven download server."""
    cache = CACHE / f"{asset}_{kind}_1k.jpg"
    if refresh or not cache.exists():
        req = urllib.request.Request(URL.format(id=asset, kind=kind), headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=120) as resp:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(resp.read())
    return Image.open(io.BytesIO(cache.read_bytes())).convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--refresh", action="store_true", help="download again even if data/raw/polyhaven has it"
    )
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for layer, asset in LAYERS.items():
        for kind, name in (("diff", "color"), ("nor_gl", "normal")):
            image = fetch(asset, kind, args.refresh).resize((SIZE_PX, SIZE_PX), Image.LANCZOS)
            path = OUT / f"{layer}_{name}.jpg"
            image.save(path, quality=88, optimize=True)
            print(f"{layer:<7} {name:<6} <- {asset:<18} {path.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()

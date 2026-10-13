"""Render a tile as a PNG (hillshade + land cover + value) for a quick visual check.

Usage: uv run python -m src.mapprep.preview --tile chouf_01   → docs/figures/tile_chouf_01.png
       uv run python -m src.mapprep.preview --synthetic 7     → docs/figures/tile_synthetic_7.png
"""

from __future__ import annotations

import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402

from src.config import ROOT, load_config  # noqa: E402
from src.mapprep.build_tile import MAPS_DIR  # noqa: E402
from src.mapprep.synthetic import procedural_map  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402

LANDCOVER_COLORS = {
    10: "#2f6b2f",
    20: "#8a9a3b",
    30: "#d8cf7a",
    40: "#e6a95c",
    50: "#c0392b",
    60: "#b5aa99",
    80: "#3b7dd8",
}


def hillshade(
    elevation: np.ndarray, cell_m: float = 30.0, azimuth: float = 315.0, altitude: float = 45.0
) -> np.ndarray:
    """Classic hillshade (light from the north-west) for shaded-relief maps."""
    dz_drow, dz_dcol = np.gradient(elevation, cell_m)
    slope = np.arctan(np.hypot(dz_dcol, dz_drow))
    aspect = np.arctan2(-dz_dcol, dz_drow)
    az, alt = np.radians(azimuth), np.radians(altitude)
    return np.clip(np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect), 0, 1)


def render(tile: TileMap, path) -> None:
    codes = sorted(LANDCOVER_COLORS)
    index = np.searchsorted(codes, tile.landcover).clip(0, len(codes) - 1)
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    axes[0].imshow(hillshade(tile.elevation), cmap="gray")
    axes[0].set_title(f"elevation {tile.elevation.min():.0f}–{tile.elevation.max():.0f} m")
    axes[1].imshow(hillshade(tile.elevation), cmap="gray")
    axes[1].imshow(
        index,
        cmap=ListedColormap([LANDCOVER_COLORS[c] for c in codes]),
        alpha=0.65,
        vmin=0,
        vmax=len(codes) - 1,
    )
    wr, wc = np.nonzero(tile.water_point)
    axes[1].scatter(wc, wr, s=4, c="cyan", label="water point")
    axes[1].set_title(
        "land cover (green tree · olive shrub · sand grass · orange crop · red built · blue water)"
    )
    im = axes[2].imshow(np.log1p(tile.value), cmap="magma")
    axes[2].set_title("value (log1p): village 100 · cedar 50 · farm 20")
    fig.colorbar(im, ax=axes[2], fraction=0.046)
    for ax in axes:
        ax.set_xticks([])
        ax.set_yticks([])
    fig.suptitle(f"{tile.tile_id} — {tile.meta.get('name', '')}  (north up, 30 m cells)")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tile")
    parser.add_argument("--synthetic", type=int)
    args = parser.parse_args()
    cfg = load_config()
    if args.synthetic is not None:
        tile = procedural_map(256, args.synthetic, cfg, list(cfg["fire"]["fuel_models"]))
    else:
        tile = TileMap.load(MAPS_DIR / args.tile)
    out_dir = ROOT / "docs" / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"tile_{tile.tile_id}.png"
    render(tile, path)
    print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

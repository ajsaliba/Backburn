"""Print a compact summary of a large/binary artifact instead of reading it raw.

Usage: uv run python scripts/inspect_artifact.py <path>
Supports .npz/.npy (shapes, dtypes, min/max/mean), .json/.json.gz episodes and maps
(keys, frame count, metrics at the end), .tif (needs rasterio). Keeps Claude's context small.
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np


def describe_array(name: str, arr: np.ndarray) -> str:
    """One line: name, shape, dtype and basic statistics."""
    if arr.size and np.issubdtype(arr.dtype, np.number):
        return (f"{name:<14} {str(arr.shape):<14} {str(arr.dtype):<8} "
                f"min={arr.min():.3g} max={arr.max():.3g} mean={arr.mean():.3g}")  # fmt: skip
    return f"{name:<14} {str(arr.shape):<14} {arr.dtype}"


def summarize_json(data: dict) -> list[str]:
    """Summaries for episode files and viewer map files."""
    lines = [f"keys: {list(data)}"]
    if "frames" in data:
        frames = data["frames"]
        lines.append(
            f"contract_version={data.get('contract_version')} header={json.dumps(data.get('header', {}))[:300]}"
        )
        lines.append(f"frames={len(frames)} last t={frames[-1]['t'] if frames else None}")
        if frames:
            lines.append(f"final metrics: {frames[-1].get('metrics')}")
            n_changes = sum(len(f.get("fire", [])) for f in frames)
            n_events = sum(len(f.get("events", [])) for f in frames)
            lines.append(
                f"cell changes={n_changes} events={n_events} units={[u['id'] for u in frames[0]['units']]}"
            )
    if "layers" in data:
        for name, values in data["layers"].items():
            arr = np.asarray(values)
            lines.append(describe_array(name, arr))
    return lines


def main() -> None:
    path = Path(sys.argv[1])
    name = path.name
    if name.endswith((".npz", ".npy")):
        loaded = np.load(path, allow_pickle=False)
        items = loaded.items() if hasattr(loaded, "items") else [("array", loaded)]
        for key, arr in items:
            print(describe_array(key, arr))
    elif name.endswith(".json.gz"):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            print("\n".join(summarize_json(json.load(fh))))
    elif name.endswith(".json"):
        print("\n".join(summarize_json(json.loads(path.read_text(encoding="utf-8")))))
    elif name.endswith((".tif", ".tiff")):
        import rasterio

        with rasterio.open(path) as src:
            print(f"crs={src.crs} size={src.width}x{src.height} res={src.res} bounds={src.bounds}")
            print(describe_array("band1", src.read(1)))
    else:
        print(f"{path}: {path.stat().st_size / 1e6:.2f} MB (unsupported type)")


if __name__ == "__main__":
    main()

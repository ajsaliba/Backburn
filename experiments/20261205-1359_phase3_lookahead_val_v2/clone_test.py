"""Can a WildfireEnv be cloned mid-episode (copy.deepcopy, read-only tile data shared) and step identically?"""

import copy
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.eval.run_set import load_set  # noqa: E402
from src.policies import get_policy  # noqa: E402


def shared_memo(env) -> dict:
    """Big read-only objects: shared between the env and its clone, not copied."""
    memo = {}
    for name in ("tiles", "cfg", "table", "static"):
        obj = getattr(env, name, None)
        if obj is not None:
            memo[id(obj)] = obj
    return memo


def main() -> None:
    spec = load_set("val_v2")[5]
    from src.config import load_config
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap

    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), load_config())
    env = WildfireEnv(split=split, map_source="tiles")
    near = get_policy("nearest")
    rng = np.random.default_rng(0)
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    for _ in range(6):
        obs, *_ = env.step(near(obs, env.action_masks(), env.fleet, rng))
    sizes = {k: len(__import__("pickle").dumps(v)) for k, v in vars(env).items() if not k.startswith("__")}
    print("largest attrs (pickled bytes):", sorted(sizes.items(), key=lambda kv: -kv[1])[:8])
    t0 = time.perf_counter()
    twin = copy.deepcopy(env, shared_memo(env))
    print(f"deepcopy {1000 * (time.perf_counter() - t0):.0f} ms")
    same = True
    for _ in range(8):
        a = near(obs, env.action_masks(), env.fleet, rng)
        o1, r1, t1, u1, _ = env.step(a)
        o2, r2, t2, u2, _ = twin.step(a)
        same &= all(np.array_equal(o1[k], o2[k]) for k in o1) and r1 == r2 and t1 == t2 and u1 == u2
        obs = o1
        if t1 or u1:
            break
    print("clone steps identically:", same)
    t0 = time.perf_counter()
    for _ in range(5):
        copy.deepcopy(env, shared_memo(env))
    print(f"deepcopy mean {200 * (time.perf_counter() - t0):.0f} ms")


if __name__ == "__main__":
    main()

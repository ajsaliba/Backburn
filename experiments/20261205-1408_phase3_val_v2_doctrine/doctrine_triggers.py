"""How often do the doctrine rules fire on val-v2 (nearest playing)? Separate fires, threatened villages, orders changed."""

import json
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402


def one(spec):
    from src.baselines import _doctrine as D
    from src.config import load_config
    from src.contract import Channel
    from src.env.wildfire_env import WildfireEnv
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap
    from src.policies import get_policy

    env = WildfireEnv(split=tile_split(TileMap.load(MAPS_DIR / spec["tile"]), load_config()), map_source="tiles")
    near, doc = get_policy("nearest"), get_policy("doctrine")
    rng = np.random.default_rng(0)
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    c = {"decisions": 0, "two_or_more_fires": 0, "new_fire_with_burning": 0, "village_blocks_any": 0,
         "village_threatened_30min": 0, "village_threatened_60min": 0, "orders_changed": 0}  # fmt: skip
    done = False
    while not done:
        m = env.action_masks()
        grid = obs["grid"]
        c["decisions"] += 1
        c["new_fire_with_burning"] += int(len(D._new_fires(grid)) > 0)
        from scipy import ndimage

        fp = (grid[Channel.BURNING] > 0.5) | (grid[Channel.BURNED] > 0.5)
        c["two_or_more_fires"] += int(ndimage.label(fp, structure=np.ones((3, 3)))[1] >= 2)
        village = grid[Channel.VALUE] > D._cfg()["village_value_min"]
        c["village_blocks_any"] += int(village.any())
        c["village_threatened_30min"] += int(D._threatened_village(grid) is not None)
        arrival = (1.0 - grid[Channel.THREAT]) * 360.0
        c["village_threatened_60min"] += int((village & (grid[Channel.BURNED] <= 0.5) & (arrival <= 60)).any())
        a, b = near(obs, m, env.fleet, rng), doc(obs, m, env.fleet, rng)
        c["orders_changed"] += int((a != b).any())
        obs, _, te, tr, _ = env.step(b)
        done = te or tr
    return spec["id"], c


if __name__ == "__main__":
    from src.eval.run_set import load_set
    from src.parallel import single_threaded_workers

    single_threaded_workers()
    with Pool(8) as pool:
        res = dict(pool.map(one, load_set("val_v2")))
    tot = {k: sum(r[k] for r in res.values()) for k in next(iter(res.values()))}
    fires = {k: sum(r[k] > 0 for r in res.values()) for k in tot}
    out = {"decisions_total": tot, "fires_with_at_least_one": fires, "per_fire": res}
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({"decisions_total": tot, "fires_with_at_least_one": fires}, indent=1))

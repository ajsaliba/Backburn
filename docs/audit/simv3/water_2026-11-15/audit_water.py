"""Water audit (read-only): replay episodes with logging wrapped around FireGrid / Helicopter. No src change.

Run from the repo root:  uv run --no-sync python <this file> <out_dir>
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

from src.contract import CELL_SIZE_M, CellState  # noqa: E402
from src.fire import spread as sp  # noqa: E402
from src.units import helicopter as hm  # noqa: E402

UNB, BRN, BRD, WET, FBK, NF = (int(s) for s in CellState)
DEMO = [("chouf_01", 13, 10.0), ("akkar_01", 8, 11.0), ("bank_28", 13, 9.0), ("bentael_01", 7, 12.0), ("bank_42", 29, 9.0)]
LOG: dict = {}
ENV = {"env": None}


def _t() -> int:
    return int(ENV["env"].t)


def _front_dist(state: np.ndarray, r: int, c: int) -> float:
    br, bc = np.nonzero(state == BRN)
    if br.size == 0:
        return float("nan")
    return float(np.hypot(br - r, bc - c).min() * CELL_SIZE_M)


def _edge(state: np.ndarray, r: int, c: int) -> bool:
    h, w = state.shape
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            rr, cc = r + dr, c + dc
            if (dr or dc) and 0 <= rr < h and 0 <= cc < w and state[rr, cc] in (UNB, WET):
                return True
    return False


_orig_apply = sp.FireGrid.apply_water
_orig_step = sp.FireGrid.step
_orig_adv = hm.Helicopter._advance
_orig_drop = hm.Helicopter._drop


def apply_water(self, row, col, minutes=None, litres=None, by=None):
    before = int(self.state[row, col])
    wl = float(self.wet_left[row, col])
    dist = _front_dist(self.state, row, col)
    edge = _edge(self.state, row, col) if before == BRN else None
    ok = _orig_apply(self, row, col, minutes=minutes, litres=litres, by=by)
    after = int(self.state[row, col])
    rec = dict(t=_t(), r=int(row), c=int(col), eff_L=float(litres), by=by, before=before, after=after,
               wet_left_before=wl, front_m=dist, edge=edge, changed=bool(ok), extinguished=bool(self.extinguished[row, col]))
    LOG["water"].append(rec)
    if after == WET:
        LOG["wet_hist"].setdefault(row * self.w + col, []).append(rec)
    return ok


def step(self, dt_min=1.0):
    before = self.state.copy()
    wl = self.wet_left.copy()
    ext_before = self.extinguished.copy()
    burning_before = before == BRN
    res = _orig_step(self, dt_min)
    t = _t()
    spots = set(int(i) for i in res.spot_cells)
    fade_min = float(self.cfg["wet"]["duration_min"]) * float(self.cfg["wet"]["fade_fraction"])
    for idx in res.newly_burning:
        idx = int(idx)
        r, c = divmod(idx, self.w)
        hist = LOG["wet_hist"].get(idx)
        if before[r, c] != WET and not hist:
            continue
        if before[r, c] == WET:
            phase = "full" if wl[r, c] >= fade_min else "fading"
        else:
            phase = "expired"
        cause = "ember" if idx in spots else "spread"
        if cause == "spread":
            r0, r1, c0, c1 = max(r - 2, 0), min(r + 3, self.h), max(c - 2, 0), min(c + 3, self.w)
            if (burning_before[r0:r1, c0:c1] & self.crown[r0:r1, c0:c1]).any():
                cause = "spread (crown source)"
        last = hist[-1] if hist else None
        first = hist[0] if hist else None
        LOG["rewet_ignitions"].append(dict(
            t=t, r=r, c=c, phase=phase, cause=cause, wet_left_at_ignition=float(wl[r, c]) if before[r, c] == WET else 0.0,
            first_wet_t=first["t"] if first else None, last_wet_t=last["t"] if last else None,
            n_wettings=len(hist) if hist else 0, eff_L_total=float(sum(h["eff_L"] for h in hist)) if hist else 0.0,
            units=sorted({h["by"] for h in hist}) if hist else [], minutes_since_last_wet=(t - last["t"]) if last else None,
        ))
    # A2: a put-out cell that burns again, or changes state at all
    bad = ext_before & (self.state != BRD)
    for idx in np.flatnonzero(bad):
        LOG["putout_reburn"].append(dict(t=t, cell=int(idx), state=int(self.state.ravel()[idx])))
    return res


def advance(self, ctx, budget):
    m = _t()
    ph0 = self.phase
    out = _orig_adv(self, ctx, budget)
    if ph0 != "dropping" and self.phase == "dropping":
        LOG["drops_open"][self.uid] = dict(start=m + 1 - out, start_xy=(float(self.x), float(self.y)))
    return out


def drop(self, ctx):
    m = _t()
    x0, y0 = float(self.x), float(self.y)
    n_before = len(ctx.events)
    _orig_drop(self, ctx)
    ev = ctx.events[n_before]
    op = LOG["drops_open"].pop(self.uid, {})
    LOG["drops"].append(dict(uid=self.uid, minute=m, start=op.get("start"), heli_xy=(x0, y0), land_xy=(ev["x"], ev["y"]),
                             target=list(self.target_cell)))
    return None


sp.FireGrid.apply_water = apply_water
sp.FireGrid.step = step
hm.Helicopter._advance = advance
hm.Helicopter._drop = drop


def run(job: dict) -> dict:
    from src.config import load_config
    from src.env.wildfire_env import WildfireEnv
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap
    from src.policies import get_policy

    for k in ("water", "rewet_ignitions", "putout_reburn", "drops"):
        LOG[k] = []
    LOG["wet_hist"], LOG["drops_open"] = {}, {}
    if job["kind"] == "demo":
        split = tile_split(TileMap.load(MAPS_DIR / job["tile"]), load_config())
        assert split != "test"
        env = WildfireEnv(record=True, policy_name="nearest", split=split)
        ENV["env"] = env
        obs, _ = env.reset(seed=job["seed"], options={"true_north": True, "tile_id": job["tile"], "start_hour": job["hour"]})
        rng = np.random.default_rng(job["seed"])
    else:
        spec = job["spec"]
        split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), load_config())
        assert split != "test"
        env = WildfireEnv(record=True, policy_name="nearest", split=split, map_source="tiles")
        ENV["env"] = env
        obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
        rng = np.random.default_rng(spec["sim_seed"])
    pol = get_policy("nearest")
    done, info = False, {}
    while not done:
        obs, _r, term, trunc, info = env.step(pol(obs, env.action_masks(), env.fleet, rng))
        done = term or trunc
    fire = env.fire
    cat = env.fuel_category
    village = cat == "village"
    value = env.window.value
    burned_v = village & (fire.state == BRD) & ~fire.extinguished
    putout_v = village & fire.extinguished
    burning_v = village & (fire.state == BRN)
    ever_v = int((village & np.isin(fire.state, [BRN, BRD])).sum())
    # A5: positions in the recorded frames around each drop
    frames = env.recorder.to_dict()["frames"]
    by_t = {f["t"]: f for f in frames}
    for d in LOG["drops"]:
        out = {}
        for k, ft in (("frame", d["minute"] + 1), ("next", d["minute"] + 2)):
            f = by_t.get(ft)
            u = next((u for u in f["units"] if u["id"] == d["uid"]), None) if f else None
            if u:
                p = np.asarray(u["path"], float)
                lx, ly = d["land_xy"]
                out[k] = dict(status=u["status"], end_xy=(u["x"], u["y"]), end_from_land_m=float(np.hypot(u["x"] - lx, u["y"] - ly)),
                              path_points=len(p), path_start_from_land_m=float(np.hypot(p[0, 0] - lx, p[0, 1] - ly)) if len(p) else None,
                              has_drop_event=any(e["type"] == "drop" and e.get("unit") == d["uid"] for e in f["events"]))
        d["recorded"] = out
    # count cells wetted per drop / spray event: group water records by (t, unit)
    per_event: dict = {}
    for w in LOG["water"]:
        per_event.setdefault((w["t"], w["by"]), []).append(w)
    return dict(
        id=job["id"], minutes=env.t, burned_ha=info["burned_ha"], value_lost=info["value_lost"], water_used_L=info["water_used_L"],
        crews_caught=int(info["crews_caught"]), escaped=bool(info["escaped"]), fire_out=bool(info["fire_out"]),
        extinguish_L=dict(zip(*np.unique(cat, return_index=False), strict=False)) if False else None,
        water=LOG["water"], rewet=LOG["rewet_ignitions"], putout_reburn=LOG["putout_reburn"], drops=LOG["drops"],
        cells_per_event=[dict(t=k[0], by=k[1], n=len(v), n_wet=sum(1 for x in v if x["after"] == WET)) for k, v in per_event.items()],
        village=dict(cells=int(village.sum()), burned_not_putout=int(burned_v.sum()), put_out=int(putout_v.sum()),
                     burning_at_end=int(burning_v.sum()), ever_burned=ever_v,
                     value_lost_village=float(value[burned_v | burning_v].sum()), value_putout_not_counted=float(value[putout_v].sum())),
        extinguished_total=int(fire.extinguished.sum()), extinguished_value=float(value[fire.extinguished].sum()),
        house_cells=_house_cells(env),
    )


def _house_cells(env) -> dict:
    """Cells the viewer draws houses on (land cover 50 = built-up) and their final state in the data."""
    lc = getattr(env.window, "landcover", None)
    if lc is None:
        return {}
    built = np.asarray(lc) == 50
    f = env.fire
    return dict(built=int(built.sum()), burned=int((built & (f.state == BRD) & ~f.extinguished).sum()),
                put_out=int((built & f.extinguished).sum()), burning=int((built & (f.state == BRN)).sum()),
                built_not_village_fuel=int((built & (env.fuel_category != "village")).sum()))


def jobs() -> list[dict]:
    import yaml

    out = [dict(kind="demo", tile=t, seed=s, hour=h, id=f"{t}_nearest_s{s}") for t, s, h in DEMO]
    allv = yaml.safe_load((ROOT / "configs" / "val_set.yaml").read_text(encoding="utf-8"))["scenarios"]
    want = {"bentael_01": 10, "akkar_01": 5, "chouf_01": 5}  # 20 val scenarios across the three val-set tiles, in file order
    val = []
    for v in allv:
        if want.get(v["tile"], 0) > 0:
            want[v["tile"]] -= 1
            val.append(v)
    out += [dict(kind="val", spec=v, id=v["id"]) for v in val]
    return out


def _safe(o):
    if isinstance(o, dict):
        return {str(k): _safe(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_safe(v) for v in o]
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, float) and o != o:
        return None
    return o


if __name__ == "__main__":
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    js = jobs()
    if len(sys.argv) > 2:
        js = js[: int(sys.argv[2])]
    with ProcessPoolExecutor(8) as ex:
        for res in ex.map(run, js):
            (out_dir / f"{res['id']}.json").write_text(json.dumps(_safe(res)), encoding="utf-8")
            print(res["id"], res["minutes"], round(res["burned_ha"], 1), len(res["water"]), len(res["rewet"]), len(res["putout_reburn"]), flush=True)

"""Phase 4d/4e unit audit on val fires (default fleet): off-road trucks, crews on impassable cells, stacking, speed caps,
helicopter status cycle, interception. Writes audit_<policy>.json + one path image per fire.

Usage: uv run python scripts/audit_units.py OUT_DIR id1,id2,id3 [nearest|nearest_line]
The interception log wraps Helicopter._drop inside this script only (audit, not used by the env).
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import yaml  # noqa: E402

sys.path.insert(0, str(Path.cwd()))
from src.config import load_config  # noqa: E402
from src.contract import CELL_SIZE_M, CellState, CrewMode, UnitType  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402
from src.policies import get_policy  # noqa: E402
from src.units import helicopter as heli_mod  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
IDS = sys.argv[2].split(",")
POLICY = sys.argv[3] if len(sys.argv) > 3 else "nearest"
cfg = load_config()
specs = {s["id"]: s for s in yaml.safe_load(open("configs/val_set.yaml", encoding="utf-8"))["scenarios"]}

# Interception log: every drop's target vs the front at that moment (patched in, audit only).
DROPS: list[dict] = []
_orig_drop = heli_mod.Helicopter._drop


def _logged_drop(self, ctx):
    tr, tc = self.target_cell
    state = ctx.fire.state
    gap = int(ctx.fire_gap()[tr, tc]) if hasattr(ctx, "fire_gap") else -1
    arrival = float(ctx.arrival_min[tr, tc]) if getattr(ctx, "arrival_min", None) is not None else None
    DROPS.append(
        {
            "t": ctx.t_min,
            "unit": self.uid,
            "target_state": int(state[tr, tc]),
            "cells_ahead_of_front": gap,
            "arrival_min": arrival,
        }
    )
    return _orig_drop(self, ctx)


heli_mod.Helicopter._drop = _logged_drop

caps = {
    "heli": cfg["units"]["helicopter"]["speed_clean_kmh"] * 1000.0 / 60.0,  # the faster leg (D219)
    "engine": max(max(cfg["units"]["roads"]["speed_kmh"].values()), cfg["units"]["roads"]["offmap_speed_kmh"])
    / 0.06,
    "crew_on_foot": cfg["units"]["crew"]["walk_speed_kmh"]
    / 0.06
    * 1.2,  # Tobler peaks at 1.19 × flat downhill
}
report = []
for sid in IDS:
    spec = specs[sid]
    DROPS.clear()
    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
    env = WildfireEnv(split=split, map_source="tiles", record=True, policy_name=POLICY)
    rng = np.random.default_rng(spec["sim_seed"])
    obs, info = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    done = False
    while not done:
        action = np.array(get_policy("nearest")(obs, env.action_masks(), env.fleet, rng))
        if (
            POLICY == "nearest_line"
        ):  # same sectors, engines cut LINE instead of ATTACK (exercises the crews on foot)
            for u in env.units:
                if u.unit_type == UnitType.ENGINE:
                    action[2 * u.slot + 1] = int(CrewMode.LINE)
        obs, r, te, tr, info = env.step(action)
        done = te or tr
    frames = env.recorder.frames
    n = env.n_cells
    road = env.roads.speed > 0 if env.roads is not None else np.zeros((n, n), bool)
    walk_ok = env.walk_router.factor > 0 if env.walk_router is not None else np.ones((n, n), bool)
    size = n * CELL_SIZE_M
    tracks: dict[str, list] = {}
    for f in frames:
        for u in f["units"]:
            tracks.setdefault(u["id"], []).append((f["t"], u))

    def cell(x, y, n=n):
        return int(min(max(y // CELL_SIZE_M, 0), n - 1)), int(min(max(x // CELL_SIZE_M, 0), n - 1))

    def inside(x, y, size=size):
        return 0 <= x < size and 0 <= y < size

    rep = {
        "spec": sid,
        "tile": spec["tile"],
        "minutes": env.t,
        "escaped": bool(info["escaped"]),
        "fire_out": bool(info["fire_out"]),
        "crews_caught": int(info["crews_caught"]),
        "units": {},
    }
    off_road = crew_bad = 0
    for uid, tr_ in tracks.items():
        kind = uid.split("_")[0]
        xs = np.array([u["x"] for _, u in tr_])
        ys = np.array([u["y"] for _, u in tr_])
        step = np.hypot(np.diff(xs), np.diff(ys))
        e = {
            "max_m_per_min": round(float(step.max()), 1) if len(step) else 0.0,
            "over_cap_minutes": int((step > caps.get(kind, np.inf) * 1.001).sum()),
            "statuses": sorted({u["status"] for _, u in tr_}),
        }
        if kind == "engine":
            on = [(x, y) for x, y in zip(xs, ys, strict=True) if inside(x, y)]
            e["on_map_minutes"] = len(on)
            e["off_road_minutes"] = int(sum(not road[cell(x, y)] for x, y in on))
            off_road += e["off_road_minutes"]
            # on foot only (format v2 also records the walk back of the minute the crew boards, on_foot false)
            crew = [(t, u["crew"]) for t, u in tr_ if u.get("crew") and u["crew"]["on_foot"]]
            e["crew_on_foot_minutes"] = len(crew)
            e["crew_on_impassable_minutes"] = int(sum(not walk_ok[cell(c["x"], c["y"])] for _, c in crew))
            crew_bad += e["crew_on_impassable_minutes"]
            cx = np.array([c["x"] for _, c in crew])
            cy = np.array([c["y"] for _, c in crew])
            ct = np.array([t for t, _ in crew])
            consecutive = np.diff(ct) == 1
            cstep = np.hypot(np.diff(cx), np.diff(cy))[consecutive] if len(crew) > 1 else np.array([])
            e["crew_max_m_per_min"] = round(float(cstep.max()), 1) if cstep.size else 0.0
            e["crew_over_cap_minutes"] = int((cstep > caps["crew_on_foot"] * 1.001).sum())
        rep["units"][uid] = e
    rep["engine_off_road_minutes"] = off_road
    rep["crew_on_impassable_minutes"] = crew_bad
    # Stacking: two engines on the same cell in the same minute while not driving (parked / working / waiting),
    # outside the station before they leave.
    stack = 0
    stack_status: dict = {}
    station = cell(*env.station) if inside(*env.station) else None
    for f in frames:
        items = [
            (cell(u["x"], u["y"]), u["status"])
            for u in f["units"]
            if u["id"].startswith("engine")
            and inside(u["x"], u["y"])
            and u["status"] not in ("traveling", "idle")
        ]
        items = [(c, st) for c, st in items if c != station]
        cells = [c for c, _ in items]
        for c, st in items:
            if cells.count(c) > 1:
                stack_status[st] = stack_status.get(st, 0) + 1
        stack += len(cells) - len(set(cells))
    rep["engine_stacked_minutes"] = stack
    rep["stacked_by_status"] = stack_status
    rep["caught_events"] = [
        (f["t"], e["unit"], round(e["x"]), round(e["y"]))
        for f in frames
        for e in f["events"]
        if e["type"] == "caught"
    ]
    # Helicopter status sequence (run lengths) of heli_1
    seq = []
    for _, u in tracks.get("heli_1", []):
        if seq and seq[-1][0] == u["status"]:
            seq[-1][1] += 1
        else:
            seq.append([u["status"], 1])
    rep["heli_1_status_runs"] = seq
    rep["drops"] = len(DROPS)
    rep["drops_on_unburned_ahead"] = sum(
        d["target_state"] == CellState.UNBURNED and d["cells_ahead_of_front"] > 0 for d in DROPS
    )
    rep["drops_detail"] = DROPS[:12]
    report.append(rep)

    # Image: final fire + unit paths (engines red, crews on foot orange, helicopters blue) + road cells
    state = env.fire.state
    img = np.ones((n, n, 3)) * 0.93
    img[road & (state == CellState.UNBURNED)] = (0.65, 0.65, 0.65)
    img[state == CellState.BURNED] = (0.25, 0.25, 0.25)
    img[state == CellState.BURNING] = (0.95, 0.35, 0.05)
    img[state == CellState.WET] = (0.4, 0.6, 1.0)
    img[state == CellState.FIREBREAK] = (0.55, 0.2, 0.6)
    fig, ax = plt.subplots(figsize=(9, 9))
    ax.imshow(img, extent=(0, size, size, 0))
    colors = {"heli": "tab:blue", "engine": "tab:red", "drone": "tab:green"}
    for uid, tr_ in tracks.items():
        kind = uid.split("_")[0]
        pts = np.array([(u["x"], u["y"]) for _, u in tr_])
        ax.plot(pts[:, 0], pts[:, 1], "-", color=colors.get(kind, "k"), lw=1.3, alpha=0.85, label=uid)
        ax.plot(pts[-1, 0], pts[-1, 1], "o", color=colors.get(kind, "k"), ms=4)
        if kind == "engine":
            crew = np.array([(u["crew"]["x"], u["crew"]["y"]) for _, u in tr_ if u.get("crew")])
            if crew.size:
                ax.plot(crew[:, 0], crew[:, 1], ".", color="darkorange", ms=3)
    ax.plot([], [], ".", color="darkorange", label="crews on foot")
    ax.set_xlim(0, size)
    ax.set_ylim(size, 0)
    ax.set_title(
        f"{sid}: {POLICY}, fleet 3·4·0·3 (Phase 4d/4e)\n"
        "grey = road cells · purple = cut line · blue = wet · dark = burned · orange = burning"
    )
    ax.legend(loc="upper right", fontsize=7, ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / f"paths_{POLICY}_{sid}.png", dpi=110)
    plt.close(fig)

summary = {
    k: sum(r[k] for r in report)
    for k in ("engine_off_road_minutes", "crew_on_impassable_minutes", "engine_stacked_minutes")
}
summary["over_cap_minutes"] = sum(
    e.get("over_cap_minutes", 0) + e.get("crew_over_cap_minutes", 0)
    for r in report
    for e in r["units"].values()
)
print(json.dumps(summary))
for r in report:
    print(
        r["spec"],
        r["minutes"],
        "esc",
        r["escaped"],
        "out",
        r["fire_out"],
        "caught",
        r["crews_caught"],
        "offroad",
        r["engine_off_road_minutes"],
        "crew_bad",
        r["crew_on_impassable_minutes"],
        "stacked",
        r["engine_stacked_minutes"],
        r["stacked_by_status"],
        r["caught_events"],
        "drops",
        r["drops"],
        "ahead",
        r["drops_on_unburned_ahead"],
    )
    for uid, e in r["units"].items():
        if uid.startswith("engine"):
            print("   ", uid, e)
    print("    heli_1:", r["heli_1_status_runs"][:24])
(OUT / f"audit_{POLICY}.json").write_text(
    json.dumps({"summary": summary, "fires": report}, indent=1), encoding="utf-8"
)

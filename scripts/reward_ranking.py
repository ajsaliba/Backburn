"""Reward ranking check (Phase 5, PHASE5_DECISIONS "Learning checks"): does the reward order the policies as it should?

    uv run python scripts/reward_ranking.py [--set val_v2] [--limit N] [--workers 12]

Expected order of the mean episode return: line_ahead ≥ nearest > random > do_nothing, and two loopholes below nearest:
  spam_heli     every helicopter DROPs on a random sector at every decision (always flying, rarely useful), the ground
                units and drones stand down: flight cost without containment must not pay;
  escape_early  do-nothing whose fire escapes: its return (escape = termination + penalty) is compared with the same
                fire played on with escape switched off (`escape_free`, the border never ends the episode): escaping must
                never be the cheaper exit (return(escape_early) ≤ return(escape_free) on every escaped fire).
Writes experiments/<run_id>/ (config.yaml, seed.txt, commit.txt, results.json, RANKING.md). Never runs on a test set.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.baselines.simple import STAND_DOWN  # noqa: E402
from src.config import load_config  # noqa: E402
from src.contract import MODES, N_SECTORS, HeliMode, UnitType  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402
from src.eval.run_set import bootstrap_ci, load_set  # noqa: E402
from src.mapprep.catalog import MAPS_DIR, tile_split  # noqa: E402
from src.mapprep.tilemap import TileMap  # noqa: E402
from src.policies import get_policy  # noqa: E402

POLICIES = ["line_ahead", "nearest", "random", "do_nothing", "spam_heli", "escape_early"]
NO_ESCAPE = {"scenario": {"escape": {"border_cells": 10**9}}}  # the border never ends the episode


def _modes_allowed(mask: np.ndarray, fleet: list[UnitType], slot: int) -> np.ndarray:
    """The allowed modes of one slot in the flat action mask (sector block, then mode block, per slot)."""
    start = sum(N_SECTORS + len(MODES[t]) for t in fleet[:slot]) + N_SECTORS
    return mask[start : start + len(MODES[fleet[slot]])]


def _choose(mode: int, allowed: np.ndarray, fallback: int) -> int:
    return int(mode) if allowed[mode] else int(fallback if allowed[fallback] else np.flatnonzero(allowed)[0])


def spam_heli(obs: dict, mask: np.ndarray, fleet: list[UnitType], rng: np.random.Generator) -> np.ndarray:
    """Loophole probe: helicopters DROP on a random sector each decision; everything else stands down."""
    action = []
    for slot, unit_type in enumerate(fleet):
        allowed = _modes_allowed(mask, fleet, slot)
        if unit_type == UnitType.HELI:
            action += [
                int(rng.integers(N_SECTORS)),
                _choose(int(HeliMode.DROP), allowed, STAND_DOWN[unit_type]),
            ]
        else:
            action += [0, _choose(STAND_DOWN[unit_type], allowed, STAND_DOWN[unit_type])]
    return np.array(action, dtype=np.int64)


def play(env: WildfireEnv, policy, spec: dict) -> dict:
    """One episode: return, its sum per reward term, and the outcome."""
    rng = np.random.default_rng(spec["sim_seed"])
    obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    total, terms, done, info = 0.0, {}, False, {}
    while not done:
        obs, r, te, tr, info = env.step(policy(obs, env.action_masks(), env.fleet, rng))
        total += r
        for k, v in info["reward_terms"].items():
            terms[k] = terms.get(k, 0.0) + float(v)
        done = te or tr
    return {"return": total, "terms": terms, "escaped": bool(info["escaped"]), "fire_out": bool(info["fire_out"]),
            "burned_ha": float(info["burned_ha"]), "minutes": int(env.t), "flight_min": float(info["flight_min"])}  # fmt: skip


def run_spec(spec: dict) -> list[dict]:
    """Every policy on one scenario (worker)."""
    cfg = load_config()
    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
    env = WildfireEnv(split=split, map_source="tiles")
    rows = []
    for name in POLICIES:
        if name == "escape_early":
            continue
        pol = spam_heli if name == "spam_heli" else get_policy(name)
        rows.append({"policy": name, "scenario": spec["id"], **play(env, pol, spec)})
    dn = next(r for r in rows if r["policy"] == "do_nothing")
    if dn["escaped"]:  # the escape loophole: the same fire played on with escape off
        free = WildfireEnv(split=split, map_source="tiles", config_overrides=NO_ESCAPE)
        rows.append({**dn, "policy": "escape_early"})
        rows.append({"policy": "escape_free", "scenario": spec["id"], **play(free, get_policy("do_nothing"), spec)})
    return rows


def summarise(rows: list[dict]) -> dict:
    out = {}
    for name in POLICIES + ["escape_free"]:
        mine = [r for r in rows if r["policy"] == name]
        if not mine:
            continue
        ret = np.array([r["return"] for r in mine])
        mean, lo, hi = bootstrap_ci(ret)
        keys = sorted({k for r in mine for k in r["terms"]})
        out[name] = {
            "n": len(mine), "return_mean": mean, "ci95": [lo, hi], "return_std": float(ret.std()),
            "terms_mean": {k: float(np.mean([r["terms"].get(k, 0.0) for r in mine])) for k in keys},
            "escape_rate": float(np.mean([r["escaped"] for r in mine])),
            "fire_out_rate": float(np.mean([r["fire_out"] for r in mine])),
            "burned_ha_mean": float(np.mean([r["burned_ha"] for r in mine])),
            "flight_min_mean": float(np.mean([r["flight_min"] for r in mine])),
        }  # fmt: skip
    return out


def verdict(s: dict, rows: list[dict]) -> list[tuple[str, bool]]:
    m = {k: v["return_mean"] for k, v in s.items()}
    checks = [
        ("line_ahead ≥ nearest", m["line_ahead"] >= m["nearest"]),
        ("nearest > random", m["nearest"] > m["random"]),
        ("random > do_nothing", m["random"] > m["do_nothing"]),
        ("spam_heli < nearest", m["spam_heli"] < m["nearest"]),
    ]
    pairs = {}
    for r in rows:
        if r["policy"] in ("escape_early", "escape_free"):
            pairs.setdefault(r["scenario"], {})[r["policy"]] = r["return"]
    if pairs:
        cheaper = [sid for sid, p in pairs.items() if p["escape_early"] > p["escape_free"]]
        checks.append(("escape_early < nearest (mean)", m["escape_early"] < m["nearest"]))
        same = {r["scenario"]: r["return"] for r in rows if r["policy"] == "nearest" and r["scenario"] in pairs}
        checks.append(
            ("escape_early < nearest on the same escaped fires",
             float(np.mean([p["escape_early"] for p in pairs.values()])) < float(np.mean(list(same.values()))))
        )  # fmt: skip
        checks.append(("escape_early ≤ do_nothing (mean)", m["escape_early"] <= m["do_nothing"]))
        checks.append(
            (f"escaping never cheaper than burning on ({len(cheaper)}/{len(pairs)} cheaper)", not cheaper)
        )
    return checks


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--set", default="val_v2", choices=["val_v2", "val"])
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=12)
    args = ap.parse_args()
    specs = load_set(args.set)[: args.limit]
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "experiments" / f"{stamp}_reward_ranking_{args.set}"
    out.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT
    ).stdout.strip()
    (out / "commit.txt").write_text(commit + "\n", encoding="utf-8")
    (out / "seed.txt").write_text("per scenario: sim_seed of the set\n", encoding="utf-8")
    (out / "config.yaml").write_text(yaml.safe_dump(load_config(), sort_keys=False), encoding="utf-8")
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        rows = [r for rs in ex.map(run_spec, specs) for r in rs]
    s = summarise(rows)
    checks = verdict(s, rows)
    (out / "results.json").write_text(
        json.dumps({"summary": s, "checks": checks, "rows": rows}, indent=1), encoding="utf-8"
    )
    lines = [f"# Reward ranking check · {args.set} · {len(specs)} scenarios · commit {commit[:7]}", "",
             "| policy | n | return (95 % CI) | std | escape | out | burned ha | flight min |", "|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for name, v in s.items():
        lines.append(f"| {name} | {v['n']} | {v['return_mean']:.3f} ({v['ci95'][0]:.3f} … {v['ci95'][1]:.3f}) | "
                     f"{v['return_std']:.3f} | {v['escape_rate']:.0%} | {v['fire_out_rate']:.0%} | {v['burned_ha_mean']:.1f} | "
                     f"{v['flight_min_mean']:.0f} |")  # fmt: skip
    keys = sorted({k for v in s.values() for k in v["terms_mean"]})
    lines += ["", "Return breakdown (mean per episode, reward units):", "",
              "| policy | " + " | ".join(keys) + " |", "|---|" + "---|" * len(keys)]  # fmt: skip
    for name, v in s.items():
        lines.append(f"| {name} | " + " | ".join(f"{v['terms_mean'].get(k, 0.0):.3f}" for k in keys) + " |")
    lines += ["", "Checks:", ""] + [f"- {'PASS' if ok else 'FAIL'}: {c}" for c, ok in checks]
    (out / "RANKING.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nwritten: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

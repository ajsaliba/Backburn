"""Long run A (team 2026-12-06): fit the unit-centric actor (`src.agents._unitnet`) by imitation only.

    uv run python experiments/20261206-2005_longrun/imitate.py --out experiments/<new folder> [--device cuda|cpu]

Start: R1's weights (critic exact, frozen); only the new actor head is trained (cross-entropy on the teacher's whole
action, 26 masked categoricals). Data, never written to:
  - DAgger store (experiments/20261205-1413_phase3_dagger/checkpoints/demos, nearest's labels; 1,000 teacher episodes
    + 3 rounds of 300 clone episodes). Held out: the SAME rows its own fits held out (last 10 % of the teacher
    episodes of each stage), so the old network's numbers on them are directly comparable. The held rows were not
    saved; the episodes are found again from the rows (rows are stored episode after episode; the elevation channel
    is fixed within an episode) and checked against the episode counts in dagger.json.
  - PPO-LEI round 1 play (experiments/20261206-1310_lei/checkpoints/r1_play, the lookahead's chosen actions, 300
    episodes). Held out: every 10th episode (i % 10 == 9), as round 1's distill did.
Reported on the held-out rows of each set: cross-entropy, sector accuracy (present units), sector-move recall (the
teacher moves a present unit), whole-action agreement, mode accuracy; for the new actor and, at epoch 0, for R1's
policy and the DAgger clone (with and without its keep bonus).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
R1 = ROOT / "experiments" / "20261205-1818_finetune_R1" / "model.zip"
DAGGER = ROOT / "experiments" / "20261205-1413_phase3_dagger"
CLONE = DAGGER / "fit3_keep4" / "bc.zip"
LEI = ROOT / "experiments" / "20261206-1310_lei" / "checkpoints" / "r1_play"
SET = {  # 🔴 experiment settings (not tuned), saved to config.yaml
    "seed": 1, "lr": 1e-3, "batch": 256, "epochs_max": 15, "patience": 3, "chunk_rows": 2048, "chunks_per_step": 2,
    "grad_clip": 1.0, "lei_held_every": 10, "unit_head": {},
}  # fmt: skip
KEYS = ("grid", "vec", "mask", "action")


def log(out: Path, msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(out / "imitate.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ------------------------------------------------------------------------------------------------------------ data
def dagger_split(out: Path) -> tuple[np.ndarray, np.ndarray, np.memmap, dict]:
    """(train rows, held rows, memmaps, check) of the DAgger store, held = its own held-out episodes."""
    rep = json.loads((DAGGER / "dagger.json").read_text(encoding="utf-8"))
    arr = {k: np.load(DAGGER / "checkpoints" / "demos" / f"{k}.npy", mmap_mode="r") for k in (*KEYS, "source")}
    n = sum(c["kept_samples"] for c in rep["collect"])
    start, held, check = 0, [], []
    for c in rep["collect"]:
        rows = np.arange(start, start + c["kept_samples"])
        if c["held_out_episodes"]:
            sig = np.array([float(arr["grid"][i, 6].sum()) for i in rows])  # elevation: fixed within an episode
            first = np.flatnonzero(np.r_[True, np.abs(np.diff(sig)) > 0.5])  # first row of every episode
            eps = np.split(rows, first[1:])
            held.extend(np.concatenate(eps[-c["held_out_episodes"]:]))
            check.append({"stage": c["stage"], "episodes_logged": c["episodes"], "episodes_found": len(eps),
                          "held_episodes": c["held_out_episodes"], "held_rows": int(sum(map(len, eps[-c["held_out_episodes"]:])))})  # fmt: skip
        start += c["kept_samples"]
    held = np.array(sorted(held))
    train = np.setdiff1d(np.arange(n), held)
    log(out, f"DAgger store: {n} rows, held {len(held)} ({json.dumps(check)})")
    return train, held, arr, {"rows": n, "episode_check": check}


def lei_split() -> tuple[list[dict], dict]:
    """(train episodes in RAM, held arrays) of the LEI round-1 play shards."""
    train, held = [], []
    for i, p in enumerate(sorted(LEI.glob("ep_*.npz"))):
        with np.load(p) as z:
            (held if i % SET["lei_held_every"] == SET["lei_held_every"] - 1 else train).append({k: z[k] for k in KEYS})
    cat = {k: np.concatenate([e[k] for e in held]) for k in KEYS}
    return train, cat


def take(arr, rows) -> dict:
    return {k: np.asarray(arr[k][rows]) for k in KEYS}


# ------------------------------------------------------------------------------------------------------- metrics
def evaluate(policy, data: dict, device, torch, bs: int = 256) -> dict:
    """CE and agreement of `policy` (deterministic, masked) with the labels on `data`."""
    from src.agents.network import _current_orders

    sums = {"ce": 0.0}
    pres_n = sec_ok = mode_ok = move_n = move_ok = whole = 0
    n = len(data["action"])
    policy.set_training_mode(False)
    with torch.no_grad():
        for s in range(0, n, bs):
            sl = slice(s, min(s + bs, n))
            obs = {"grid": torch.as_tensor(data["grid"][sl], device=device).float() / 255.0,
                   "vec": torch.as_tensor(data["vec"][sl], device=device)}  # fmt: skip
            acts = torch.as_tensor(data["action"][sl], device=device)
            dist = policy.get_distribution(obs, action_masks=data["mask"][sl])
            sums["ce"] += float(-dist.log_prob(acts).sum())
            pred = dist.get_actions(deterministic=True)
            cur, present = _current_orders(obs["vec"].float())
            present = present.bool()
            ps, ts, pm, tm = pred[:, 0::2], acts[:, 0::2], pred[:, 1::2], acts[:, 1::2]
            pres_n += int(present.sum())
            sec_ok += int(((ps == ts) & present).sum())
            mode_ok += int(((pm == tm) & present).sum())
            moved = present & (ts != cur)
            move_n += int(moved.sum())
            move_ok += int(((ps == ts) & moved).sum())
            whole += int((pred == acts).all(1).sum())
    return {"rows": n, "ce": round(sums["ce"] / n, 4), "sector_acc": round(sec_ok / pres_n, 4),
            "move_recall": round(move_ok / max(move_n, 1), 4), "teacher_moves": move_n,
            "whole_action": round(whole / n, 4), "mode_acc": round(mode_ok / pres_n, 4)}  # fmt: skip


def eval_all(policy, held: dict, device, torch) -> dict:
    out = {name: evaluate(policy, d, device, torch) for name, d in held.items()}
    rows = sum(v["rows"] for v in out.values())
    out["ce_all"] = round(sum(v["ce"] * v["rows"] for k, v in out.items() if k in held) / rows, 4)
    return out


# ----------------------------------------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    out = args.out if args.out.is_absolute() else ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)

    import torch
    import yaml
    from sb3_contrib import MaskablePPO

    from src.agents._unitnet import _UnitPolicy

    device = torch.device("cuda" if args.device == "cuda" and torch.cuda.is_available() else "cpu")
    torch.manual_seed(SET["seed"])
    rng = np.random.default_rng(SET["seed"])
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    (out / "commit.txt").write_text(commit + "\n", encoding="utf-8")
    (out / "seed.txt").write_text(f"{SET['seed']}\n", encoding="utf-8")
    (out / "config.yaml").write_text(yaml.safe_dump({"imitation": {**SET, "device": str(device), "start": str(R1.relative_to(ROOT)),
                                                     "data": [str(DAGGER.relative_to(ROOT)), str(LEI.relative_to(ROOT))]}}),
                                     encoding="utf-8")  # fmt: skip
    shutil.copyfile(R1.parent / "model_meta.json", out / "model_meta.json")  # same contract, spaces, reward
    log(out, f"device {device}; commit {commit[:9]}")

    d_train, d_held, d_arr, d_check = dagger_split(out)
    l_train, l_held = lei_split()
    held = {"dagger_nearest": take(d_arr, d_held), "lei_lookahead": l_held}
    log(out, f"LEI: {len(l_train)} train episodes ({sum(len(e['action']) for e in l_train)} rows), held {len(l_held['action'])} rows")

    # the starting point: R1 with its actor replaced by the (untrained) unit head
    model = MaskablePPO.load(R1, device=device)
    kw = {**model.policy_kwargs, "unit_head": SET["unit_head"]}
    policy = _UnitPolicy(model.observation_space, model.action_space, model.lr_schedule, **kw).to(device)
    missing, unexpected = policy.load_state_dict(model.policy.state_dict(), strict=False)
    assert not unexpected and all(k.startswith("_unit_head") for k in missing), (missing, unexpected)
    baselines = {"R1": eval_all(model.policy, held, device, torch)}
    clone = MaskablePPO.load(CLONE, device=device)
    baselines["DAgger clone fit3_keep4 (keep bonus on)"] = eval_all(clone.policy, held, device, torch)
    with torch.no_grad():
        clone.policy._keep_weight.zero_()
    baselines["DAgger clone fit3_keep4 (keep bonus 0 = network alone)"] = eval_all(clone.policy, held, device, torch)
    del clone
    for k, v in baselines.items():
        log(out, f"baseline {k}: {json.dumps(v)}")

    head = policy._unit_head
    for p in policy.parameters():
        p.requires_grad_(False)
    for p in head.parameters():
        p.requires_grad_(True)
    opt = torch.optim.Adam(head.parameters(), lr=SET["lr"])

    # chunks: contiguous DAgger train rows (memmap reads stay sequential) and groups of LEI train episodes
    cr = SET["chunk_rows"]
    chunks = [("d", d_train[i : i + cr]) for i in range(0, len(d_train), cr)]
    group, size = [], 0
    for i, e in enumerate(l_train):
        group.append(i)
        size += len(e["action"])
        if size >= cr or i == len(l_train) - 1:
            chunks.append(("l", list(group)))
            group, size = [], 0

    def load_chunk(c) -> dict:
        if c[0] == "d":
            return take(d_arr, c[1])
        return {k: np.concatenate([l_train[i][k] for i in c[1]]) for k in KEYS}

    first = eval_all(policy, held, device, torch)
    history = [{"epoch": 0, "held": first}]
    best, best_state, bad = first["ce_all"], {k: v.detach().clone() for k, v in head.state_dict().items()}, 0
    log(out, f"epoch 0 (untrained head): {json.dumps(first)}")
    for epoch in range(1, SET["epochs_max"] + 1):
        t0 = time.time()
        policy.set_training_mode(True)
        tot, n_seen = 0.0, 0
        order = rng.permutation(len(chunks))
        for j in range(0, len(order), SET["chunks_per_step"]):
            parts = [load_chunk(chunks[c]) for c in order[j : j + SET["chunks_per_step"]]]
            data = {k: np.concatenate([p[k] for p in parts]) for k in KEYS}
            perm = rng.permutation(len(data["action"]))
            for s in range(0, len(perm), SET["batch"]):
                idx = np.sort(perm[s : s + SET["batch"]])
                obs = {"grid": torch.as_tensor(data["grid"][idx], device=device).float() / 255.0,
                       "vec": torch.as_tensor(data["vec"][idx], device=device)}  # fmt: skip
                dist = policy.get_distribution(obs, action_masks=data["mask"][idx])
                loss = -dist.log_prob(torch.as_tensor(data["action"][idx], device=device)).mean()
                if not torch.isfinite(loss):
                    log(out, f"NONFINITE loss at epoch {epoch}")
                    sys.exit(3)
                opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(head.parameters(), SET["grad_clip"])
                opt.step()
                tot += float(loss) * len(idx)
                n_seen += len(idx)
        ev = eval_all(policy, held, device, torch)
        row = {"epoch": epoch, "train_ce": round(tot / n_seen, 4), "held": ev, "minutes": round((time.time() - t0) / 60, 1)}
        if ev["ce_all"] < best:
            best, best_state, bad = ev["ce_all"], {k: v.detach().clone() for k, v in head.state_dict().items()}, 0
            row["best"] = True
        else:
            bad += 1
        history.append(row)
        log(out, f"epoch {epoch}: {json.dumps(row)}")
        (out / "history.json").write_text(json.dumps({"baselines": baselines, "dagger_check": d_check,
                                                      "history": history}, indent=1), encoding="utf-8")  # fmt: skip
        if bad >= SET["patience"]:
            log(out, f"early stop: no held-out improvement for {bad} epochs")
            break

    head.load_state_dict(best_state)
    model.policy = policy
    model.policy_class = _UnitPolicy
    model.policy_kwargs = kw
    tmp = out / "model.tmp.zip"
    model.save(tmp)
    os.replace(tmp, out / "model.zip")
    best_row = min(history, key=lambda r: r["held"]["ce_all"])
    (out / "metrics.json").write_text(json.dumps({"best_epoch": best_row["epoch"], "held": best_row["held"],
                                                  "baselines": baselines, "dagger_check": d_check,
                                                  "train_rows": int(len(d_train) + sum(len(e["action"]) for e in l_train)),
                                                  "device": str(device)}, indent=1), encoding="utf-8")  # fmt: skip
    # reload check: the saved file plays through the normal loader path
    again = MaskablePPO.load(out / "model.zip", device=device)
    assert type(again.policy).__name__ == "_UnitPolicy"
    log(out, f"DONE best epoch {best_row['epoch']}: {json.dumps(best_row['held'])}")


if __name__ == "__main__":
    main()

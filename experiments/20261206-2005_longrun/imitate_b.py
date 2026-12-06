"""Long run A2, U1b (team 2026-12-06 21:35): the U1 imitation again, with sector MOVES up-weighted.

    uv run python experiments/20261206-2005_longrun/imitate_b.py --out experiments/<new folder> [--device cuda|cpu]

Same network, start (R1 + a fresh unit head, seed 1), data, held-out rows, optimiser and batch as U1 (imitate.py,
whose data / metric functions are reused unchanged). Two changes, both fixed before training (PLAN_LONGRUN §A2):
  1. Class weight on the sector part of every present unit: the label either keeps the unit's current sector (stay)
     or sends it elsewhere (move). Counted over the TRAINING rows: w_move = N / (2 N_move), w_stay = N / (2 N_stay),
     so moves and stays carry equal total weight and the mean sector weight stays 1. Modes and absent slots: weight 1.
  2. Epoch choice = the highest held-out move recall, pooled over both held sets (correct moves / teacher moves);
     ties → the lower combined held-out CE. Early stop after 3 epochs without a better pooled move recall.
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import imitate as base  # noqa: E402  (U1's script: data split, metrics; read-only reuse)

ROOT, R1, KEYS = base.ROOT, base.R1, base.KEYS
SET = {**base.SET, "weighting": "moves and stays equal (sector part of present units)",
       "selection": "max pooled held-out move recall, ties -> lower combined held CE", "start": "R1 + fresh unit head"}  # fmt: skip


def pooled_recall(ev: dict) -> float:
    ok = sum(ev[k]["move_recall"] * ev[k]["teacher_moves"] for k in ("dagger_nearest", "lei_lookahead"))
    return ok / sum(ev[k]["teacher_moves"] for k in ("dagger_nearest", "lei_lookahead"))


def count_moves(vec: np.ndarray, action: np.ndarray, torch, cur_fn) -> tuple[int, int]:
    """(stays, moves) among present units of these rows."""
    cur, present = cur_fn(torch.as_tensor(np.asarray(vec)).float())
    cur, present = cur.numpy(), present.numpy() > 0
    moved = present & (np.asarray(action)[:, 0::2] != cur)
    return int((present & ~moved).sum()), int(moved.sum())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    out = args.out if args.out.is_absolute() else ROOT / args.out
    out.mkdir(parents=True, exist_ok=False)

    import torch
    import yaml
    from sb3_contrib import MaskablePPO

    from src.agents._unitnet import _UnitPolicy
    from src.agents.network import _current_orders

    device = torch.device("cuda" if args.device == "cuda" and torch.cuda.is_available() else "cpu")
    torch.manual_seed(SET["seed"])
    rng = np.random.default_rng(SET["seed"])
    log = lambda m: base.log(out, m)  # noqa: E731
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    (out / "commit.txt").write_text(commit + "\n", encoding="utf-8")
    (out / "seed.txt").write_text(f"{SET['seed']}\n", encoding="utf-8")
    shutil.copyfile(R1.parent / "model_meta.json", out / "model_meta.json")
    log(f"U1b; device {device}; commit {commit[:9]}")

    d_train, d_held, d_arr, d_check = base.dagger_split(out)
    l_train, l_held = base.lei_split()
    held = {"dagger_nearest": base.take(d_arr, d_held), "lei_lookahead": l_held}

    stays, moves = count_moves(d_arr["vec"][d_train], d_arr["action"][d_train], torch, _current_orders)
    for e in l_train:
        s, m = count_moves(e["vec"], e["action"], torch, _current_orders)
        stays, moves = stays + s, moves + m
    n = stays + moves
    w_stay, w_move = n / (2 * stays), n / (2 * moves)
    SET["class_counts"] = {"stays": stays, "moves": moves, "w_stay": round(w_stay, 4), "w_move": round(w_move, 4)}
    log(f"training present-unit sector labels: {stays} stays, {moves} moves -> w_stay {w_stay:.3f}, w_move {w_move:.3f}")
    (out / "config.yaml").write_text(yaml.safe_dump({"imitation_b": {**SET, "device": str(device), "start_model": str(R1.relative_to(ROOT)),
                                                     "data": [str(base.DAGGER.relative_to(ROOT)), str(base.LEI.relative_to(ROOT))]}}),
                                     encoding="utf-8")  # fmt: skip

    model = MaskablePPO.load(R1, device=device)
    kw = {**model.policy_kwargs, "unit_head": SET["unit_head"]}
    policy = _UnitPolicy(model.observation_space, model.action_space, model.lr_schedule, **kw).to(device)
    missing, unexpected = policy.load_state_dict(model.policy.state_dict(), strict=False)
    assert not unexpected and all(k.startswith("_unit_head") for k in missing), (missing, unexpected)
    head = policy._unit_head
    for p in policy.parameters():
        p.requires_grad_(False)
    for p in head.parameters():
        p.requires_grad_(True)
    opt = torch.optim.Adam(head.parameters(), lr=SET["lr"])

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
            return base.take(d_arr, c[1])
        return {k: np.concatenate([l_train[i][k] for i in c[1]]) for k in KEYS}

    def key(ev: dict) -> tuple:  # larger is better
        return (round(pooled_recall(ev), 6), -ev["ce_all"])

    first = base.eval_all(policy, held, device, torch)
    first["move_recall_pooled"] = round(pooled_recall(first), 4)
    history = [{"epoch": 0, "held": first}]
    best, best_state, bad = key(first), {k: v.detach().clone() for k, v in head.state_dict().items()}, 0
    log(f"epoch 0 (untrained head): {json.dumps(first)}")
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
                acts = torch.as_tensor(data["action"][idx], device=device)
                dist = policy.get_distribution(obs, action_masks=data["mask"][idx])
                lp = torch.stack([d.log_prob(a) for d, a in zip(dist.distributions, torch.unbind(acts, dim=1), strict=True)], dim=1)
                cur, present = _current_orders(obs["vec"].float())
                moved = (acts[:, 0::2] != cur).float()
                w = torch.ones_like(lp)
                w[:, 0::2] = torch.where(present > 0, w_move * moved + w_stay * (1 - moved), torch.ones_like(moved))
                loss = -(w * lp).sum(1).mean()
                if not torch.isfinite(loss):
                    log(f"NONFINITE loss at epoch {epoch}")
                    sys.exit(3)
                opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(head.parameters(), SET["grad_clip"])
                opt.step()
                tot += float(loss) * len(idx)
                n_seen += len(idx)
        ev = base.eval_all(policy, held, device, torch)
        ev["move_recall_pooled"] = round(pooled_recall(ev), 4)
        row = {"epoch": epoch, "train_weighted_ce": round(tot / n_seen, 4), "held": ev, "minutes": round((time.time() - t0) / 60, 1)}
        if key(ev) > best:
            best, best_state, bad = key(ev), {k: v.detach().clone() for k, v in head.state_dict().items()}, 0
            row["best"] = True
        else:
            bad += 1
        history.append(row)
        log(f"epoch {epoch}: {json.dumps(row)}")
        (out / "history.json").write_text(json.dumps({"dagger_check": d_check, "history": history}, indent=1), encoding="utf-8")
        if bad >= SET["patience"]:
            log(f"early stop: no better pooled held-out move recall for {bad} epochs")
            break

    head.load_state_dict(best_state)
    model.policy = policy
    model.policy_class = _UnitPolicy
    model.policy_kwargs = kw
    tmp = out / "model.tmp.zip"
    model.save(tmp)
    os.replace(tmp, out / "model.zip")
    best_row = max(history, key=lambda r: key(r["held"]))
    (out / "metrics.json").write_text(json.dumps({"best_epoch": best_row["epoch"], "held": best_row["held"],
                                                  "class_counts": SET["class_counts"], "dagger_check": d_check,
                                                  "train_rows": int(len(d_train) + sum(len(e["action"]) for e in l_train)),
                                                  "device": str(device)}, indent=1), encoding="utf-8")  # fmt: skip
    again = MaskablePPO.load(out / "model.zip", device=device)
    assert type(again.policy).__name__ == "_UnitPolicy"
    log(f"DONE best epoch {best_row['epoch']}: {json.dumps(best_row['held'])}")


if __name__ == "__main__":
    main()

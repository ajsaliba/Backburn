"""Pack the final models (2026-12-07) into dist/final_models_2026-12-07.zip (gitignored, never committed).

    uv run python experiments/20261207-0930_test2/pack.py

Copies (never moves) each model with its metadata, plus the demo replays if recorded, and writes a README.md with
every file's SHA-256 and how to load, evaluate and replay. Refuses to overwrite an existing zip.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
E = ROOT / "experiments"
# first try (final_models_2026-12-07.zip) stopped at the README (brace bug), kept as is: new name
OUT = ROOT / "dist" / "final_models_2026-12-07_b.zip"
REPLAYS = ROOT / "dist" / "demo_replays_2026-12-07"
COMMIT_NOTE = "the repo at tag pre-test or later (branch work/2026-12-05 / results/2026-12-05)"

PARTS = {
    "L1_final_commander": {
        "what": "L1 = lookahead(R1), the final commander: R1's actor + critic, 4 candidates (PPO det, PPO sampled, "
        "nearest, line_ahead), 2 decision intervals, score r1 + γ r2 + γ² V(s2). val-v2 −0.929.",
        "files": {
            "R1_model.zip": E / "20261205-1818_finetune_R1/model.zip",
            "R1_model_meta.json": E / "20261205-1818_finetune_R1/model_meta.json",
            "R1_finetune.json": E / "20261205-1818_finetune_R1/finetune.json",
            "reward_scale.json": E / "20261125-1532_commander/reward_scale.json",
            "lookahead_l1.py": E / "20261206-0016_sweep_R1_lookahead_val_v2/lookahead.py",
            "lookahead_v.py": E / "20261206-2005_longrun/lookahead_v.py",
            "lookahead_test.py": E / "20261207-0930_test2/lookahead_test.py",
        },
        "config": {"actor": "R1_model.zip", "critics": ["R1_model.zip"], "horizon": 2, "samples": 1,
                   "candidates": ["ppo_det", "ppo_sample", "nearest", "line_ahead"], "gamma": 0.99,
                   "reward_scale_file": "reward_scale.json", "ties": "first candidate in the list"},  # fmt: skip
    },
    "U1b_best_pure_policy": {
        "what": "U1b, unit-centric actor (D241) by imitation with balanced moves; critic = R1's. val-v2 −1.112.",
        "files": {
            "model.zip": E / "20261206-2145_unitnet_U1b_imitation/model.zip",
            "model_meta.json": E / "20261206-2145_unitnet_U1b_imitation/model_meta.json",
            "metrics.json": E / "20261206-2145_unitnet_U1b_imitation/metrics.json",
        },
    },
    "B_best": {
        "what": "B best = ft_84480 of the PPO fine-tune of U1b (β 0.1, lr 1e-4, ent 0.002, ~2.6 active h). val-v2 −1.107.",
        "files": {
            "ft_84480.zip": E / "20261207-0333_longrun_B_ppo/checkpoints/ft_84480.zip",
            "model_meta.json": E / "20261207-0333_longrun_B_ppo/model_meta.json",
            "finetune.json": E / "20261207-0333_longrun_B_ppo/finetune.json",
        },
    },
    "lab_PPO_best": {
        "what": "full_3366240, best checkpoint of the 72 h BC + MaskablePPO run (seed 1). val-v2 −1.276; first test use.",
        "files": {
            "full_3366240_steps.zip": E / "20261125-1532_commander/checkpoints/full_3366240_steps.zip",
            "model_meta.json": E / "20261125-1532_commander/model_meta.json",
            "reward_scale.json": E / "20261125-1532_commander/reward_scale.json",
            "training_check.json": E / "20261125-1532_commander/training_check.json",
        },
    },
    "DAgger_clone": {
        "what": "fit3_keep4, DAgger clone of nearest (D236), start + anchor of R1. val-v2 −1.236.",
        "files": {
            "bc.zip": E / "20261205-1413_phase3_dagger/fit3_keep4/bc.zip",
            "model_meta.json": E / "20261205-1413_phase3_dagger/fit3_keep4/model_meta.json",
            "metrics.json": E / "20261205-1413_phase3_dagger/fit3_keep4/metrics.json",
        },
    },
}


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _readme(rows: list[tuple[str, int, str]]) -> str:
    body = "\n".join(f"| `{n}` | {s / 1e6:.1f} MB | `{h}` |" for n, s, h in rows)
    parts = "\n".join(f"- **{k}/**: {v['what']}" for k, v in PARTS.items())
    return f"""# Final models, wildfire commander (2026-12-07)

Five models of the COE550 wildfire RL project, with their metadata. All are contract v3 (Phase 5 reward), 13 unit
slots, observation grid 14 × 96 × 96 + vec 208. Results: `docs/report/RL_EXPERIMENTS_2026.md` and
`docs/audit/fine_tuning/TEST2_2026-12-07.md` in the repo. Loading needs the project code ({COMMIT_NOTE}): U1b and
B best use the private `src/agents/_unitnet.py` network class.

{parts}
- **demo_replays/** (if present): L1 vs nearest vs U1b on 4 val-v2 fires at 09:00, true north (viewer files).

## Load
```python
from src.policies import get_policy                     # any model below as a policy (obs, mask, fleet, rng) -> action
pi = get_policy("ppo:<folder>/model.zip")               # refuses a model of another contract
from sb3_contrib import MaskablePPO                     # or the SB3 model itself (actor + critic)
m = MaskablePPO.load("<folder>/model.zip", device="cpu")
# Light load: SB3 allocates a rollout buffer of n_steps x n_envs observations at load (1.32 GB for these models; the
# files themselves hold only weights + optimizer state). For inference, override the sizes: same weights, 1 MB buffer
# (checked on R1: identical state_dict).
m = MaskablePPO.load("<folder>/model.zip", device="cpu", custom_objects={{"n_envs": 1, "n_steps": 2, "batch_size": 2}})
```

## Evaluate (validation sets; test sets only with --final, already used twice)
```bash
uv run python scripts/validate_training.py --set val_v2 --workers 6 --out experiments/<new> \\
    --policies nearest "U1b=ppo:<U1b>/model.zip"        # one PPO model per run: each copy loads a 1.2 GB buffer
uv run python experiments/20261206-2005_longrun/lookahead_v.py --set val_v2 --workers 8 \\
    --out experiments/<new> --actor <L1>/R1_model.zip  # = L1 (defaults); --actor <U1b> = lookahead(U1b)
```

## Replay
Every replay has a new name (`<fire>_<policy>_demo1207`), so copying never overwrites an existing replay. Copy
`demo_replays/runs/*.json.gz` into `web/public/data/runs/`; copy a `demo_replays/maps/*` file only if no file of that
name exists there; append the entries of `demo_replays/runs/index.json` to the viewer's `runs/index.json` (keep every
existing entry), then
`cd web && npm run dev`. These are model-based runs: the viewer-truth CI job cannot replay them (not registered
policies), so keep them out of the committed index.

## Files and SHA-256
| file | size | sha256 |
|---|---|---|
{body}
"""


def _size_before(items: list) -> None:
    """Report the raw size before building (team note: target < 2 GB)."""
    total = sum(src.stat().st_size if isinstance(src, Path) else len(src.encode()) for _, src in items)
    print(f"raw size before zipping: {total / 1e6:.0f} MB in {len(items)} files")
    assert total < 2e9, "over 2 GB: stop and ask"


def main() -> None:
    assert not OUT.exists(), f"{OUT} exists: never overwritten"
    OUT.parent.mkdir(exist_ok=True)
    rows, items = [], []
    for part, spec in PARTS.items():
        for name, src in spec["files"].items():
            items.append((f"{part}/{name}", src))
        if "config" in spec:
            items.append((f"{part}/lookahead_config.json", json.dumps(spec["config"], indent=1)))
    if REPLAYS.exists():
        items += [(f"demo_replays/{p.relative_to(REPLAYS).as_posix()}", p) for p in sorted(REPLAYS.rglob("*")) if p.is_file()]
    _size_before(items)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, src in items:
            if isinstance(src, Path):
                z.write(src, arc)
                rows.append((arc, src.stat().st_size, _sha(src)))
            else:
                data = src.encode("utf-8")
                z.writestr(arc, data)
                rows.append((arc, len(data), hashlib.sha256(data).hexdigest()))
        z.writestr("README.md", _readme(rows))
    (OUT.with_suffix(".zip.sha256")).write_text(f"{_sha(OUT)}  {OUT.name}\n", encoding="utf-8")
    print(OUT, f"{OUT.stat().st_size / 1e6:.0f} MB", len(rows), "files")


if __name__ == "__main__":
    main()

# The final models (2026-12-07): what they are, how they score, how to use them

One page for the report, the slides and the demo. Numbers come from Charbel's audit files (linked in each section), and
nothing here is re-measured. Full story: [`docs/report/RL_EXPERIMENTS_2026.md`](report/RL_EXPERIMENTS_2026.md).

**The two RL versions the simulator and Brain mode show:**

| In the viewer | What it is | File (run folder) |
|---|---|---|
| **Original PPO (72 h)** · label `lab_ppo` | the first trained commander: behaviour cloning from `nearest`, then 72 hours of MaskablePPO through the curriculum on the lab PCs; best checkpoint on validation | `experiments/20261125-1532_commander/checkpoints/full_3366240_steps.zip` |
| **Fine-tuned (U1b)** · label `U1b` | Charbel's fine-tuning (Dec 5–7): R1's critic kept exactly, a new **unit-centric actor** trained on `nearest`'s and the lookahead's orders with moves weighted up | `experiments/20261206-2145_unitnet_U1b_imitation/model.zip` |

The team chose U1b as "the fine-tuned version" on 2026-12-07 because it is the best pure network on both validation and
test. Strictly, U1b was trained by **imitation** (supervised), starting from R1, which is the PPO fine-tune. Say so if
asked; R1 and B (below) are the PPO fine-tunes.

## 1. All five models of the package

| Model | How it was made | val-v2 (60 fires) | test-v2 (60 fires, 95 % CI) | Used for |
|---|---|---|---|---|
| **L1** = lookahead(R1) | not a new network: R1 + a 10-minute lookahead on simulator copies (§4) | **−0.929** | −3.697 (−5.838 … −1.556) | the **final commander** (replays only: 2.7 s per decision) |
| **U1b** | R1's critic + unit-centric actor, imitation with balanced moves (D241*) | −1.112 | **−3.437** (−5.032 … −1.841) | **Fine-tuned** version in the viewer |
| **B best** | PPO fine-tune of U1b, 2.6 active hours, checkpoint ft_84480 (D242*, D243*) | −1.107 | −3.644 (−5.546 … −1.741) | report only |
| **R1** | PPO fine-tune of the DAgger clone, β 0.1, 261 k decisions (D235, D237) | −1.202 | −3.759 (−5.698 … −1.821) | the network inside L1 |
| **Lab PPO** `full_3366240` | BC + MaskablePPO, 72 h, seed 1 (D207–D226) | −1.276 | −3.909 (−6.119 … −1.699) | **Original** version in the viewer |
| DAgger clone `fit3_keep4` | imitation of `nearest` with DAgger rounds (D236) | −1.236 | not tested | start + anchor of R1 |
| *nearest (rule)* | *baseline* | *−1.085* | *−3.587 (−5.413 … −1.761)* | *baseline* |
| *line_ahead (rule)* | *baseline* | *−1.177* | *−3.573 (−5.269 … −1.877)* | *baseline* |
| *do-nothing* | *baseline* | *−2.645* | *−4.409 (−6.595 … −2.223)* | *baseline* |

\* D241–D243 here are the **results branch's** decisions (unit-centric actor, long run, KL fix), not Brain mode's
D241–D243 on `main`; see `PROJECT.md` §16 D246. Higher (less negative) is better. Test-v2 was used twice (first use
Dec 5, second use Dec 7 with rules committed first: [`TEST2_RULES_2026-12-07.md`](audit/fine_tuning/TEST2_RULES_2026-12-07.md)),
and the results table is [`TEST2_2026-12-07.md`](audit/fine_tuning/TEST2_2026-12-07.md).

**What to say about the results (hard rule 5: honestly):**
- **No learned policy beats `nearest` on test-v2.** U1b is +0.150 vs nearest (CI −0.122 … +0.422), a **tie**. L1
  is −0.110 (CI −0.477 … +0.256), also a tie, and it beats nearest only once the single worst fire is dropped (+0.070, CI
  +0.007 … +0.133).
- **The fine-tuning did improve on the original PPO.** On validation, U1b vs R1 is +0.090 (CI +0.008 … +0.172).
  On test-v2, L1 beats the 72 h PPO (+0.212, CI +0.100 … +0.324).
- One windy fire (`test_damour_test_27_v2`) moves every mean by several tenths: report the "without the biggest fire"
  column next to "all 60".

## 2. The original PPO: SectorCNN + keep bonus
```
grid [14, 96, 96] ─ conv 3×3, 32 ─ ReLU ─ conv 12×12 stride 12, 64 ─ ReLU → [64, 8, 8]   (one cell per action sector)
                                                + order map [13, 8, 8] (where each unit is ordered now)
                    → flatten → Linear 256 ─ ReLU ┐
vec [208] ─ Linear 64 ─ ReLU ─────────────────────┴→ 320
actor:  own copy of the CNN → 320 → Linear 256 ─ ReLU → 875 logits + "keep current sector" bonus → 26 masked softmaxes
critic: own copy of the CNN → 320 → Linear 256 ─ ReLU → V(s)
```
Why it is built like this: `docs/how-training-works.md` §2. **Its weak point** (Charbel's Phase 2 checks): it copies
*where units are* but not *where they should go next*. Its move recall on nearest's labels is about 0.3, because
"unit k at (x, y) → sector s" has to be learned separately for every (slot, sector) pair through one dense layer,
from two numbers in `vec`.

## 3. The fine-tuned U1b: a unit-centric actor (`src/agents/_unitnet.py`)
```
grid [14, N, N] + x / y channels ─ conv 3×3 ─ ReLU ─ conv 3×3 ─ ReLU → trunk [32, N, N]
trunk ─ conv kernel = stride = one sector → sector features [64, 8, 8]
trunk ─ a square of ½ the window cut around EACH unit (24 × 24 samples) ─ 2 strided convs ─ Linear 128 → crop vector
unit vector u = MLP(crop vector, the unit's own status, which slot it is, time / wind, mean sector features)   [128]
sector score(unit, s) = MLP(sector features[s], u, dx, dy, distance unit → s, "s is my current sector")
mode scores(unit)     = MLP(u)
critic: R1's, unchanged (SectorCNN critic + MLP + V(s))
```
- **Why:** "go to the burning sector nearest to *me*" is the same computation for every unit and every sector. The
  scorer learns it **once** with shared weights and sees the unit-to-sector offset directly, instead of
  inferring it from coordinates. The observation, action and mask are unchanged (contract v3).
- **Training (U1b = "U1, balanced"):** imitation on DAgger's nearest labels + R1's lookahead games. Moves and stays carry
  equal total weight (w_move 2.14, w_stay 0.65; stays are 77 % of the rows), and the epoch with the best held-out move
  recall is kept (epoch 9). **Move recall 0.82** on nearest's labels (was 0.32): the network now learns *when a unit
  should move*. ([`U1B.md`](audit/fine_tuning/U1B.md))
- **No keep bonus:** "is this my current sector" is one input of the scorer, so keeping an order is learned, not added.
- Weights: 25.1 MB (the actor is new, the critic is R1's).

## 4. L1, the final commander (why it has no brain trace)
At each decision L1 plays 4 candidate orders (R1 deterministic, R1 sampled, `nearest`, `line_ahead`) on **copies of the
simulator** for 2 decisions (10 minutes) each. It scores them r₁ + γ r₂ + γ² V(s₂) with R1's critic and gives the best
one. It is a planner around a network, not a network, so Brain mode (which opens one network's layers) cannot explain
it; its replays are in the episode list as "L1 lookahead (final)". Code:
`experiments/20261206-2005_longrun/lookahead_v.py` (an experiment script, not part of the simulator); the package keeps
a copy in `L1_final_commander/`.

## 5. Where the files are, and how to get them
- **In git (LFS):** U1b and R1 `model.zip` with their run folders, and the whole package
  `experiments/20261207-1242_final_package/final_models_2026-12-07_b.zip` (124 MB, SHA-256 `966a1731…`). After a clone:
  `git lfs pull`.
- **The original PPO** is only in the package (its run folder is on the lab PC). Unzip `lab_PPO_best/` into
  `experiments/20261125-1532_commander/`: the `.zip` goes into `checkpoints/`; `model_meta.json`, `reward_scale.json` and
  `training_check.json` go into the folder itself. The live server and the scripts expect exactly these paths.
- **SHA-256 of every file:** [`MODEL_CHECKSUMS.md`](audit/fine_tuning/MODEL_CHECKSUMS.md) and the package README.
- Loading needs the `rl` extra (PyTorch; the CPU build is enough). Models load **light** (`src/agents/loader.py`
  `_LIGHT`): the same weights without SB3's 1.3 GB rollout buffer, so both versions fit in an 8 GB laptop at once.

## 6. Use them
| What | How |
|---|---|
| Watch a fire | viewer → Episode → a `…_demo1207` replay: 4 validation fires × do-nothing, nearest, Original PPO, Fine-tuned (U1b), L1 |
| Look inside | press **B** on an Original PPO or Fine-tuned (U1b) replay. The **Map** and **version** picker at the top switches fire or version, and each version shows its burned area and return on that fire (★ = best return) |
| Live | `uv run python -m src.server.live`, then the viewer's **Live** panel → Commander: **Original PPO (72 h)** or **Fine-tuned (U1b)** (`src/server/live.py` `_TRAINED`, D245) |
| Score on validation | `uv run python scripts/validate_training.py --set val_v2 --workers 6 --out experiments/<new> --policies nearest "U1b=ppo:experiments/20261206-2145_unitnet_U1b_imitation/model.zip"` (package README) |
| New brain trace | `uv run python scripts/train_commander.py --explain <model.zip> --spec val_chouf_01_09_v2 --hour 9 --label U1b --run-id val_chouf_01_09_v2_U1b_demo1207` (after the episode exists, USER_GUIDE §6.1a) |

## 7. Limits (say them before anyone asks)
- U1b ties the rule it imitates (sector agreement with nearest 0.94 on the Chouf demo fire). "Fine-tuned" improves on
  the original PPO, not on the rule.
- Brain mode's "return-to-go" G stops at the 6 h limit, while the critic's V(s) also counts what happens after it
  (training bootstraps a truncated episode). A fire still burning at 6 h therefore shows V far below G; this is
  correct, not a bug.
- The demo fires start at 09:00, so their outcomes differ from the val-v2 numbers above (each replay shows its own).
- Saliency and evidence shares are first-order explanations (what the order is sensitive to), not a causal proof.

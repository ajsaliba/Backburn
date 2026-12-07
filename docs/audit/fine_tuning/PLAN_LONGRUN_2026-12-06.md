# Plan: the long run, night of 2026-12-06 → 07 (team 2026-12-06, replaces the R1-only extension)

Local only. Every new output goes to a NEW folder; nothing existing is overwritten, moved or deleted (fallback rule).
Learner on CUDA unless it really crashes (then automatically on the CPU). Stop on a crash loop, NaN, disk < 20 GB or a
changed test file. Driver files: `experiments/20261206-2005_longrun/`.

## 0. Protect the existing models (done 20:05)
`protect.py record`: SHA-256 of all 113 model / checkpoint files under `experiments/` (3.93 GB) →
[MODEL_CHECKSUMS.md](MODEL_CHECKSUMS.md), every file set read-only (`attrib +R`). Commit 8d46f3a, local tag
**pre-longrun**. At every STOP `protect.py verify` re-hashes them all and appends the result ("unchanged" or the list).

## A. Unit-centric actor (D241 proposed)
- `src/agents/_unitnet.py` (private module of COMMANDER, no lock change: `check_architecture.py` OK): R1's policy
  with the actor replaced. CoordConv trunk on the grid → per-sector features, plus a crop of the trunk centred on each
  unit (from its x / y in `vec`) → a unit vector; each unit's 64 sector logits come from one shared scorer of (sector
  features, unit vector, offset and distance unit → sector, "this is my current sector"); a small mode head. Same
  observation, action, mask, reward, env (contract v3). The critic is R1's, loaded exactly (values identical, checked).
- Imitation only (`imitate.py`), on the GPU, critic frozen: DAgger store (nearest's labels) + PPO-LEI round 1's 300
  lookahead games. Held out: DAgger's own held-out teacher episodes (10 % per stage, re-found from the rows) and every
  10th LEI episode.
- Reported on the held-out rows: sector accuracy (present units), whole-action agreement, sector-move recall, and the
  same for R1 and the DAgger clone (with and without its keep bonus).
- Scored on the 60 val-v2 fires, policy alone, paired vs R1's policy and nearest.
- **GATE A: held-out sector accuracy ≥ 70 % AND val-v2 mean ≥ R1's policy (−1.202).** Written to GATE_A.md.
  Note (measured before training): the teacher keeps a unit's sector ~87 % of the time, so the sector-accuracy part
  is met even by an untrained head (0.87) and by R1 (0.90); the "55 %" reference is the old network without its keep
  bonus (0.47 on these rows). Move recall and the val score are the informative numbers.
- **STOP after GATE A and report before B.**

## A2. U1b (team 2026-12-06 21:35, written before training)
GATE A's 70 % sector threshold was too weak (team): U1 ≈ R1, move recall unchanged (0.32). U1b = the same network and
imitation (`imitate_b.py`, R1 + a fresh head, seed 1, same data and held-out rows) with two changes, fixed now:
- **Class weight**: on each present unit's sector, moves and stays carry equal total weight (w = N / (2 · count),
  counted on the training rows); modes and absent slots weight 1.
- **Epoch rule**: the epoch with the highest held-out move recall, pooled over both held sets (correct moves / teacher
  moves); ties → lower combined held-out CE; early stop after 3 epochs without a better pooled recall. Not changed
  after training.
- Reported: move recall, whole-action agreement, sector accuracy; 60-fire val-v2, paired vs U1, R1 and nearest.
- Alongside on the CPU: lookahead with U1 as actor (LA(U1)) on the 60 val-v2 fires, then LA(U1b).
- B then starts from whichever of U1 / U1b scores higher on val-v2 (choice documented), **after the human "go"**.

## B. Overnight, to 05:30 (after the human "go")
- GATE A passed → PPO fine-tune of the new network (β 0.1 · lr 1e-4 · ent 0.002, anchored to its imitation start);
  else → extend R1 from its last checkpoint, same settings. New folder in both cases.
- A 20-fire quick check every 1.5 h; stop if 2 checks in a row do not improve; checkpoints every 30 min; health flags
  are logged, they do not stop the run.

## B2. B as run (team "go" 2026-12-07 03:20, written before the start)
- Start = U1b (higher val-v2 than U1, A2); anchor = start; variant R1 settings (β 0.1 · lr 1e-4 · ent 0.002); learner
  CUDA, the supervisor falls back to the CPU after a CUDA attempt that does not finish (D240); seed 1; 10 workers.
- Time: `max_hours` 4.75 active h (ends ~08:30); a hard wall-clock stop at 08:40. Checkpoints every 30 active min.
- **20-fire check**: the first 20 fires of val-v2 (`validate_training --limit 20 --light`, CPU), on the checkpoint at
  each 1.5 active h (90, 180, 270 min), and on the final model. Reference = U1b's own return on the same 20 fires
  (from its A2 val-v2 run). A check "improves" when its mean is strictly above the best so far; 2 checks in a row
  that do not improve → the run is stopped (process tree killed; the checkpoints stay).
- Other stops: crash loop (supervisor), NaN in the training log, disk < 20 GB, a test-set file (configs/test_set.yaml,
  test_v2_set.yaml) changes.
- **B best** = the checked model with the highest 20-fire mean (ties → the earlier one). It is then scored on all 60
  val-v2 fires, alone and as the lookahead's actor + critic (LA(B), as LA(U1b)). Note: the 20 selection fires are
  inside the 60, so B best's 60-fire mean is slightly optimistic; reported as such.
- **Restart 03:40** (before any result): the first attempt (`20261207-0323_longrun_B_ppo`) logged the anchor KL as inf from the first update (torch underflow with U1b's peaked head); stopped after 2 iterations, marked ABANDONED.txt, KL fixed (D243, identical wherever finite), B restarted in a new folder with the same rules.
- **Added step (team 2026-12-07 09:10, not in the rule above):** the laptop went into standby 06:31–09:03, so only check 1 ran (ft_64000). ft_84480 and ft_104960 got the same 20-fire check; B best = the best of all checked checkpoints on val (ft_84480). Result: `B_REPORT.md`.
- Then the Monday rule (D) on the 60 fires: candidates L1, LA(U1), LA(U1b), LA(B), B best, U1b, U1, R1; reported next
  to nearest, line_ahead, do-nothing. B_REPORT.md, `protect.py verify`, local tag `pre-test`, STOP. No test set, no push.

## C. Lookahead variants (light CPU, alongside)
`lookahead_v.py` = the L1 code with options; with no options it plays exactly L1 (checked on the smoke fires).
- **L1** lookahead(R1), val-v2 −0.929 (existing, the fallback).
- **L2** horizon 3 (three decision intervals, then V).
- **L3** critic = mean of R1's and R2's critics (actor R1).
- **L4** + doctrine (rules `doctrine`, `nearest_air`, `nearest_ground`) + 2 extra PPO samples.
- Smoke on 3 fires each; full 60-fire val-v2 scoring at 05:30.

## D. The Monday rule (written now, before any of tonight's numbers exist)
**Final = L1 (lookahead(R1)) unless a variant (L2, L3, L4) or the lookahead with the new policy / critic beats it on
the 60 val-v2 fires with a paired 95 % CI (t-interval over the 60 fire differences) entirely above zero.** If several
do, the one with the highest val-v2 mean. Policies alone (new network, extended R1) compete on the same rule. Ties
and "better but CI touches zero" keep L1. Then the single labelled test-v2 run of D238 (separate prompt).

At 05:30: score everything on val-v2, apply the rule, write the result, `protect.py verify`, local tag **pre-test**,
STOP. Nothing new starts after Monday 06:30.

# Phase 5 decisions (Charbel + planner, 2026-11-16) · DRAFT until the reward ranking check passes

All values 🔴 (assumptions), set in configs, with an Origin column in assumptions.md.

## Reward (mostly negative, no reward per action)
- Per minute: −(value lost) − crew caught − flight cost − small penalty per burning cell (fire still alive).
- Land values: village 45 · cropland/orchards/olive 10 · cedar/protected reserve 15 · pine/oak forest 8 · shrub/maquis 2 ·
  grass/bare 1.
- Crew caught: ≈ 1 village cell (45).
- Put-out cell: counts 0.5 of its value as lost (vs 1.0 if it burns out). No per-action bonus (no farming).
- Village exposure: a village cell with burning neighbours loses 10 % of its value per 10 min; full value if it burns.
- Burning-cell penalty: small per burning cell per minute (keeps "end the fire" pressure); must stay well below value lost.
- Flight cost: small; calibrated so one useful drop is worth more than its trip.
- Fire-out bonus: modest (≈ 5 forest cells).
- Escape = TERMINATION with a large penalty: −(value in the fire's projected path from the threat map), at least 2× the
  value burned so far, so escaping is never a cheap exit.
- 6 h limit = TRUNCATION (time limit; the value of the still-burning fire is bootstrapped by the critic). Not termination.

## Weather and scenarios
- Seasons: spring 25 % · summer 50 % · fall 25 %, each with its own dryness and wind.
- Wind: easy → medium, by curriculum stage: ≤ 10 km/h → ≤ 15 → ≤ 20 km/h. No extremes.
- Wind behaviour: slow random drift; speed eases up and down gradually (lulls allowed); direction wanders within ±30–45°;
  no 180° flips. Replaces the single wind shift.
- Ignition: random burnable cell, never fixed, ≥ 90 m from stations; stage 1 biased to grass/shrub.
- Maps: remove bank_38 (Syria). Sampling: forest 50 % · forest + villages 30 % · farmland + scrub 20 %.

## Units
- Helicopter: ~185 km/h without a bucket, ~150 km/h with a bucket slung (empty or full).
- Stuck-crew rule: a crew next to fire that hasn't moved for 3 min → retreat through the black / road; a crew idle and
  not progressing for 15 min elsewhere → re-plan.
- Attack modes: unchanged (direct ATTACK where flames allow, wet ahead, LINE).
- Drones: autonomous, scripted (head tracker + flank sweepers, each with a sector; thermal footprint ~450 m wide at
  400 m altitude). They record what they see (positions, footprint, cells seen, wind / temperature / humidity readings)
  for the viewer's sensor panel. The agent keeps full observability. Drone-only view (POMDP) = later ablation if time.

## Training
- Main: MaskablePPO (CNN + MLP; actor + critic). Entropy schedule for exploration. Reward + observation normalisation.
- Course part: tabular Q-learning (+ value iteration) on the abstract MDP only (the full env is far too large for a table).
  Abstract MDP = a small, simplified model of the same problem:
  - state: a few discrete features (fire size band, wind band, fire→village distance band, units free, time band);
  - actions: 5–6 high-level strategies (attack head, attack flanks, line ahead, protect village, hold/regroup), each
    executed by the existing rule scripts;
  - transitions + rewards: estimated by counting outcomes from many simulator rollouts;
  - value iteration = exact planning on that model; Q-learning (ε-greedy) = learning the same from samples.
  Use: the course concepts (MDP, DP, TD), an interpretable "strategy table", and a comparison point for PPO (does PPO beat
  the best abstract strategy?). Its policy will be coarse by design.
- Other algorithms considered: A2C (simpler, less sample-efficient, no masked version in sb3-contrib), DQN/branching DQN
  (joint-action explosion), SAC-discrete (unstable with multi-discrete), MCTS/model-based (the simulator is too slow),
  RecurrentPPO (only for the drone-view POMDP ablation). Decision: MaskablePPO = main; RecurrentPPO only if the drone
  ablation happens.
- DQN: not for the full env (13 units × sector × mode at once is too many joint actions). Branching DQN = stretch only.
- BC warm start: on hold. Curriculum instead (wind stages above).
- GPU: the network trains on the GPU; the simulator runs on CPU workers (the bottleneck). More CPU workers = faster.
- Learning checks (automatic): reward ranking before training (line_ahead ≥ nearest > random > do-nothing; "spam
  helicopters" and "escape early" score worse); during training: return, explained variance, entropy, KL, periodic eval vs
  baselines, auto-flag if flat or collapsing; daily replay review in the viewer.
- Compute: Charbel's PC + university PCs via setup/run scripts (OS to confirm).
- Freeze target: Nov 18 after the ranking check + loophole tests + 30-min learnability run.

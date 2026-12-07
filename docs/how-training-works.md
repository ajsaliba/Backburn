# How training works (COMMANDER, `src/agents/`, D207)

The commander is the only thing that learns. Helicopters, engines, hand crews and drones stay scripts (hard rule 6).
Every 5 simulated minutes the commander gives each of the 13 unit slots an order (sector 0–63, mode). This page
explains how it learns to give good orders, and why each choice was made, so you can defend every line.

## 1. The problem as the learner sees it
| | What it is | Consequence |
|---|---|---|
| State | continuous and huge: unit positions in metres, water in litres, wind, moisture, a 192 × 192 fire window | no table can hold it, so π(a\|s) and V(s) are **neural networks** (function approximation) |
| Observation | `grid` float32[14, 96, 96] (pooled map channels) + `vec` float32[208] (time, wind, unit status) | a CNN for the grid, a small MLP for the vector |
| Action | `MultiDiscrete`, 26 numbers (sector, mode) × 13 slots, with a mask of impossible orders | 26 categorical distributions; masked choices get probability 0 |
| Transition | the simulator; nobody writes the model down | **model-free** RL |
| Reward | per decision, value units / 1,000 (`configs/reward.yaml`) | dense: every 5 min the burned value arrives |
| Episode end | fire out or escaped → `terminated`; 6 h limit → `truncated` (bootstrapped, D10) | the critic predicts what happens after 6 h |

**Why MaskablePPO.** The state is continuous but the action is discrete, which points to a policy-gradient
actor-critic. PPO splits the joint action into 26 small softmaxes (64 sectors or 3–4 modes each), so a joint space of
about (64 · 3)^13 ≈ 10^29 orders stays learnable. **DQN** would need one Q-value per joint action. **SAC/DDPG/TD3**
are built for continuous actions. `sb3-contrib`'s MaskablePPO applies the env's `action_masks()` before sampling, so a
grounded helicopter is never sent to drop water. A recurrent policy was not used, because sb3-contrib has no masked
recurrent PPO. The seen, burned and threat channels already carry the memory the drone view (POMDP) needs.

## 2. The network (`src/agents/network.py`)
```
grid [14, 96, 96] ─ conv 3×3, 32 ─ ReLU ─ conv k=12 s=12, 64 ─ ReLU → [64, 8, 8] ┐
vec → current sector of each slot → one-hot order map               [13, 8, 8] ┴ [77, 8, 8] ─ flatten ─ Linear 256 ─ ReLU ┐
vec  [208]        ─ Linear 64 ─ ReLU ──────────────────────────────────────────────────────────────────────────────────────┴→ 320
actor:  its own SectorCNN → 320 → Linear 256 ─ ReLU → 875 logits + keep bonus (26 masked categoricals)
critic: its own SectorCNN → 320 → Linear 256 ─ ReLU → V(s)
```
The second convolution's kernel and stride equal one sector: 96 pooled cells / 8 sectors = 12. Each of its 8 × 8
output cells therefore reads exactly one action sector. "Sector 27" in the action and cell 27 of this map describe the
same 360 m × 360 m (×2 pooled) piece of ground. Sizes are in `configs/training.yaml` → `network` (🔴 starting points).

Two choices were measured, not guessed (D208, 2026-11-20, BC on `nearest` demonstrations):
- **Actor and critic each have their own CNN** (`share_features_extractor: false`). With one shared CNN, the critic's
  gradient on the shared weights was about 440, against about 0.4 for the actor's. The critic decided what the features
  meant, and the actor had to make do with them. Cost: one more CNN pass per sample in the learner.
- **ReLU in the heads** (`activation_fn: relu`, SB3's default is tanh). SectorCNN's last ReLU gives unbounded features
  (mean ≈ 10 after cloning). A tanh layer on top saturates, its slope is ≈ 0, and the actor's gradient stopped there:
  12.7 on the output layer, 0.0003 at the layer below, **0.0000** at its CNN. The CNN could not learn where the fire
  is for the actor. With ReLU, the gradient reaching the actor's CNN was 13.3.

**Current orders (D209).** A unit keeps its job only while the commander repeats the same (sector, mode). Any change
makes it re-plan: a crew's line, an engine's parking spot and a drone's lanes start over (Phase 4e). PPO *samples* every
order, so a policy that is not sure about "same sector as now" moves units every 5 minutes and they never finish
anything. `vec` holds the current sector as one number (`sector / 63`: sector 17 = 0.270, sector 18 = 0.286). Two
additions:
- **Order map.** The network reads each slot's sector back exactly (× 63, rounded; field positions from the contract's
  `VEC_UNIT_FIELDS`) and draws a 1 in that slot's channel at that sector's cell, next to the fire features of the same
  sector. Absent slots draw nothing.
- **Keep bonus** (`_KeepOrderPolicy`): logit(sector) += w_slot at the unit's current sector, one learned weight per slot,
  starting at `network.keep_bonus_init` = 4. With all other logits equal, that gives the current sector
  e⁴ / (e⁴ + 63) ≈ 46 %; the network adds its own preference on top, and BC and PPO train the weights.

Measured on 1,200 `nearest` samples on the synthetic map (last 20 % held out): the teacher repeats a present unit's sector
in 84 % of decisions.

| | held-out loss | sector agreement | teacher's kept sectors repeated |
|---|---|---|---|
| before (no map, no bonus) | 39.3 | 0.13 | 13 % |
| order map only | 38.7 | 0.13 | 12 % |
| map + bonus, start 2 | 22.6 | 0.67 | 79 % |
| **map + bonus, start 4** | 15.8 | 0.78 | 92 % |
| map + bonus, start 6 | 14.2 | 0.85 | 100 % |

The map alone does not help: 13 × 64 one-hot inputs squeeze through dense layers, and "same as now" would be a 64 × 64
identity per slot. The bonus makes "keep" a single number. Why start at 4 and not 0: BC moves a weight by about the
learning rate per Adam step (≈ 0.01 in the whole warm start). Why not 6: it never moves a unit the teacher kept, which
leaves PPO almost nothing to explore.

## 3. The reward, and why it is left alone
`r = −(Σ value newly burned + 5,000 · crews caught + 1 · heli flight min + 10,000 · escaped − 500 · fire out) / 1,000`

These are the contract's terms with the team's numbers. Training uses them **unchanged**, so the agent optimises
exactly what the evaluation reports. To check that this reward is sensible, here are the average returns of the
validation run of 2026-11-15 (60 episodes) split into their terms:

| Policy | value lost | flight | crews caught | escape | fire out | **return** |
|---|---|---|---|---|---|---|
| do nothing | −2.78 | 0 | 0 | −3.83 | 0 | **−6.62** |
| nearest | −2.65 | −0.17 | −0.50 | −3.83 | +0.09 | **−7.06** |
| line_ahead | −2.51 | −0.17 | −0.67 | −3.83 | +0.10 | **−7.07** |

What this shows:
- The rules save value (+0.13 to +0.28) but lose more to **caught crews** (−0.5 to −0.67). They score below doing
  nothing because they send crews into danger, not because the reward is wrong. Saving value *while keeping crews safe*
  is exactly the skill the commander should learn. A rule cannot learn it.
- Flight cost is small (−0.17 for ~170 flight minutes), so the agent is not scared out of flying.
- **Escapes are 58 % of every policy's loss**, and the rules change nothing there: 38 % of validation fires escape
  whatever is done. These fires add noise to learning. The `calm` curriculum stage keeps them rare early on. The
  escape penalty (10,000) is still the Phase 5 placeholder (open item).
- **No shaping:** a bonus for drops or line length would teach activity, not outcomes ("outcomes only", §5.6).
- **One scale, measured, nothing else** (`ppo.reward_scale: auto`, D223; was the fixed 0.05 of D208): the learner sees
  every reward × one positive number. Multiplying all rewards by the same positive number changes no ranking between
  policies, so the best policy is the same one; it only changes the critic's targets. The number is MEASURED at the
  start of each run: the teacher's demonstrations on stage 1 give the spread (std) of the discounted return-to-go, and
  scale = 1 / std, so the targets are about ±1, the range PPO's value loss is tuned for. Why it changed: D208's 0.05
  was measured on the old reward (std 19.3); the Phase 5 reward is about 7 × smaller (val-v2 std 2.84), so 0.05
  would have left targets of ±0.15. Example (smoke run): std 0.626 → scale 1.60. The scale is fixed for the whole run
  (`reward_scale.json`), not running statistics, so the saved model needs no statistics file. Logged rewards
  (`ep_rew_mean`, the outcome terms) stay in env units, so they can be compared with the evaluation directly.

## 4. The recipe (`src/agents/train.py`)
```mermaid
flowchart LR
  RUN["new_run_dir<br/>config + seed + commit"] --> BC1["collect_demonstrations<br/>teacher 'nearest', 12k decisions"]
  BC1 --> BC2["BC fit<br/>actor NLL + critic MSE<br/>best epoch on held-out episodes"]
  BC2 --> S1["PPO stage 'calm'<br/>10 % · 1.9 M decisions"]
  S1 --> S2["PPO stage 'windy'<br/>20 % · 3.9 M"]
  S2 --> S3["PPO stage 'full'<br/>70 % · 13.6 M"]
  S3 --> OUT["model.zip<br/>training_check.json"]
```
**Episodes and run length (D210).** There is no fixed list of training episodes. At every reset the env draws a new
one: a random train tile (62: the 60 bank tiles + Chouf + Akkar; never Bentael, Damour or Horsh Ehden), an ignition
weighted toward villages and farms, a random rotation/flip and fuel/terrain noise, start hour, wind (with its walk and
a possible shift), moisture and, from `windy` on, the fleet. Every worker env has its own seed, so a run never repeats
an episode and never runs out of them. The run is planned for **72 hours, day and night**:

| | value | where it comes from |
|---|---|---|
| decisions | 72 h × 3600 × 75 = **19.44 M** | `budget.hours`, `budget.decisions_per_s` (75 = the §15 floor at W 192) |
| episodes | ≈ **480k** | mean 36 decisions per episode in `full`, 47 in `calm` (`nearest`, 2026-11-20) |
| per tile | ≈ 7,800 episodes | every tile hit; 3,000 draws per stage gave 99.8–100 % distinct ignition cells |
| night | ≈ **45 %** of episode time | calm 14 % (day starts) · windy 38 % · full 52 % (val set: 52 % of starts outside 06–18) |

Measure the training machine's speed first (`decisions_per_s_incl_learning` in `training_check.json` of a short run
there) and put it in `budget.decisions_per_s`, so the plan fills the 72 hours. The plan is in decisions, not seconds, so
the learning-rate schedule and stage boundaries are fixed numbers and the run can be repeated. If the machine is slower
than planned, `budget.stop_at_hours` stops it when 72 hours have passed, saves `model.zip` and writes the checks;
`stages.json` and `training_check.json` say where it stopped (`planned` vs done, `stopped_at_budget_hours`). Checkpoints
every 500k decisions (45.6 MB each, ~1.8 GB over the run).

**A pause pauses the budget (D229).** The 72 hours are counted on the run's own clock (`src/agents/_clock.py`,
`_RunClock`): wall-clock time minus the time an admin kept the run paused through FLEETWATCH
([how FLEETWATCH works](how-fleet-works.md)). A suspended process cannot see its own suspension, so SENTRY, which
paused it, writes the total paused time into `experiments/<run>/pause_ledger.json` (`budget.pause_file`) before it
wakes the processes up. The deadline, the logged elapsed time, speed, ETA and `deadline_h` (plus `paused_h`), and
`training_check.json` (`run_hours`, `paused_hours`) all leave the pause out. Example: a run paused for 2 h at hour 30
still learns for 72 h and ends at wall-clock hour 74. Without the file (a run started with `train.cmd`) the clock is
the plain wall clock, exactly as before.

1. **Behaviour cloning (warm start, `bc.py`).** One env plays about 15 decisions/s, so PPO from scratch would spend
   days discovering that helicopters should fly to the flames. The teacher (`nearest` by default: of the rules, its
   crews were caught least often) plays 12,000 decisions on the training envs. The network is then trained to
   - make the teacher's order likely: `−log π(a_teacher | s)`, computed under the same mask;
   - predict the teacher's discounted return: `0.5 · (V(s) − G)²`, with `G_t = r_t + 0.99 r_{t+1} + …`. Without this
     the critic would start random, and PPO's first advantages (computed from V) would push the cloned policy around
     at random.
   Worked example: rewards [−0.02, −0.05, −10] (an escape on decision 3) give G = [−9.87, −9.85, −10.0], so every
   decision before an escape learns that it was heading somewhere bad. (The critic actually learns these × 0.05,
   the `reward_scale`: [−0.49, −0.49, −0.50].)
   - **Early stopping** (D208): the last 10 % of the samples (the last finished episodes) are never trained on. After
     each epoch the actor loss is measured on them, and BC ends with the weights of the best epoch (`epochs: 8` is
     the maximum). Measured on 1,200 samples: the held-out loss fell until epoch 3 and then rose (34 → 50 by epoch
     12) while agreement with the teacher stayed at about 0.64. The extra epochs only made the policy over-confident,
     and an over-confident start leaves PPO little room to explore. `bc.json` lists every epoch's
     `held_out_actor_loss`, and the kept epoch has `"best": true`.
2. **PPO through a curriculum.** Each stage builds fresh worker envs with its own scenario overrides (`calm`: wind
   2–6 m/s, wetter, daytime starts, no wind shift; `windy`: up to 9 m/s, random fleet; `full`: the real training
   distribution with the random fleet). After BC the learning rate starts at 1e-4 instead of 3e-4, so PPO refines the
   cloned policy instead of wiping it. It then decays linearly over the **whole run** (all three stages) to 10 % of
   its start (`lr_final_fraction`): big steps while the policy is poor, small ones at the end so it settles. Every key
   of a stage's `env_overrides` is checked against `configs/*.yaml` before the run starts, because a misspelt key would
   otherwise be ignored and the stage would silently be the full distribution.
3. **Checks written by every run** (`training_check.json`, read by `scripts/acceptance.py`): decisions/s including
   learning (budget ≥ 75 at W 192, D89); masked actions taken by the learner, counted in the rollout loop before the
   env sees them (must be 0); save → reload gives identical weights and identical actions.
4. **What TensorBoard shows.** SB3 logs `rollout/ep_rew_mean` (the return) and `ep_len_mean`. COMMANDER adds the
   outcome behind the return, per finished episode: `ep_value_lost_mean`, `ep_burned_ha_mean`, `ep_escaped_mean`,
   `ep_crews_caught_mean`, `ep_flight_min_mean`, `ep_fire_out_mean`. If the return improves, these show *why* (fewer
   crews caught? less value burned?). If it improves only because of flight minutes, that is worth knowing.

## Phase 5 additions (2026-11-24, D223, D224)

- **Entropy schedule:** the entropy bonus falls linearly from 0.002 to 0.0005 over the whole run (`_EntropySchedule`; D226, was 0.005 → 0.001).
- **KL penalty towards the clone (D226):** right after behaviour cloning a frozen copy π_BC of the policy is kept, and the PPO loss gets `+ β · KL(π_θ ‖ π_BC)` (summed over the 26 action dimensions). β starts at 0.5 and falls linearly to 0 over the first 20 % of the planned decisions, so early PPO improves on nearest instead of drifting away from it; afterwards PPO is free. Code: `src/agents/_bc_kl.py` (MaskablePPO's update loop with that one term); TensorBoard `train/bc_kl` and `train/bc_kl_coef`. The copy is never saved: model.zip is a plain MaskablePPO model.
- **Evaluation during training** (`_ValEval`): every 25,000 decisions the current model plays 12 fixed val-v2 entries
  (deterministic, mask applied) and its mean return is written next to nearest and do-nothing on the SAME entries
  (`eval.jsonl`, TensorBoard `eval/*`, train.log `VERDICT eval`). Never the test set.
- **Health flags** (`_Health`, `health.json`, train.log `HEALTH FLAG`): critic not learning (explained variance < 0),
  entropy collapse (< 25 % of its first value), policy not moving (KL < 1e-4) or moving too much (KL > 3 × target),
  flat evaluation (no gain over the best in 3 evaluations), evaluation collapse (drop > half the nearest–do-nothing
  gap). Each needs 5 updates in a row; each is raised once.
- **Observations:** checked on 117 nearest decisions (2026-11-24): every grid channel in [0, 1], every vector entry in
  [−2, 3] (unit x, y can leave the map), most in [0, 1]. No normaliser is added (it would also have to be saved and
  applied by the loader). One weak input: the wind speed now uses 0.08–0.30 of its range (≤ 20 km/h days / 15 m/s).
- **Contract check:** each run writes `model_meta.json` (contract version, reward scheme, spaces); `load_policy`
  refuses a model without it (trained before contract v3) or with another version.
- **Abstract MDP** (`src/agents/_mdp.py`, `scripts/train_commander.py --mdp`): 405 states = bands of the observation
  (fire size, wind, fire-to-village distance, free units, day/dusk/night); 5 actions = rule strategies (nearest,
  line_ahead, nearest_air, nearest_ground, do_nothing) that give the next decision's orders. Transitions and rewards
  are counted from 480 random-strategy episodes → value iteration; tabular Q-learning (ε-greedy) plays the simulator in
  10 rounds of 48 episodes. Both tables play as `mdp:<run>/mdp_vi.json` / `mdp_q.json` and are compared with the
  baselines on val-v2 (`RESULTS.md`).

## Fine-tune mode with crash safety (2026-12-05, D235)
`scripts/train_commander.py --finetune R1 --supervise` continues a saved model instead of starting from BC
(`src/agents/_finetune.py`, settings `configs/training.yaml` `finetune`). Why each piece:
- **Same simulator, same reward.** Network, PPO sizes, the stage's env settings and the reward scale (0.4575) are read
  from the *source* run (`config.yaml`, `reward_scale.json`); the new run folder's sim hash must equal the source's. A
  model fine-tuned on other rewards would optimise something else.
- **Constant settings.** lr, entropy bonus and the anchor weight β stay fixed: the 72 h run stopped improving once lr and
  entropy had decayed (D230).
- **Anchor.** β · KL(π ‖ π_anchor), π_anchor = a frozen copy of the start model (or another model, `--anchor`). It keeps
  the fine-tune near a policy we know is decent while PPO looks for better orders. Saved once as `anchor_policy.pt`
  because model.zip leaves it out.
- **Crash safety.** A checkpoint every 30 active minutes (`ft_<decisions>.zip` + `resume.json`, both written under a
  temporary name and renamed, so a crash mid-write never leaves a broken file). The supervisor restarts the training
  process after any non-zero exit (e.g. the intermittent access violation in `FireGrid._spotting`); the new process
  loads the checkpoint (weights, Adam state, decision count) and plays the remaining decisions with new env seeds. It
  gives up after 5 restarts or 2 crashes within 10 min and says why in `restarts.json`. The training is finished when
  the attempt has written `done.json`, its last file after `model.zip`, even if the process then dies while shutting down
  (seen once on Windows, exit 0xC0000005 after `done.json`); restarting then would only redo the last rollout.
- **After a reboot (D237).** A bluescreen or reboot kills the supervisor too. Re-run
  `scripts/train_commander.py --finetune-resume experiments/<run>`: it keeps `restarts.json` (the cut attempt is marked
  `interrupted`), loads the newest readable checkpoint (an older one if the newest is damaged; every file is flushed to
  disk before its rename, so this should not happen) and goes on. It does nothing when `done.json` exists.
- **Time limit (D237).** `max_hours` (5) of active time over all attempts, or `decisions` (260 k), whichever comes
  first; `done.json` says which (`stopped_by`).
- **Learner device (D240).** `learner_device` cpu | cuda | auto (auto = the source run's `env.device`, the old
  behaviour). The simulator workers always run on the CPU; only the network (forward passes while playing, PPO updates)
  moves. The laptop GPU bluescreened under PPO once, so after a CUDA attempt that did not finish (a crash, or an attempt
  cut off by a reboot) the supervisor runs every later attempt on the CPU, started with `CUDA_VISIBLE_DEVICES=-1`;
  `restarts.json` names each attempt's device and `done.json` the learner's. Measured speeds:
  `docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md` §2.

## Reading the training logs (D213)
Every run writes `experiments/<run>/logs/`:

| File | Written by | What is in it |
|---|---|---|
| `train.log` | the learner | setup (run, plan, machine, model), behaviour cloning, one block per PPO rollout + the last update, stage ends, the checks, any crash with its traceback |
| `worker_<k>.log` | simulator worker k | one block per finished episode; any crash of that worker with its traceback and scenario |
| `*.jsonl` | the same | the same records as JSON, one per line, numbers as fields (for plots, `grep`, pandas) |

Every line is `time | level | process | stage | COMPONENT | message`. The component is the part of the system the line
is about:

| Component | What its lines tell you |
|---|---|
| LOGBOOK | run folder, commit, simulator version; checkpoints and the saved model |
| ALMANAC | the run plan (hours × decisions/s, stages), each stage's overrides, simulator switches (drones off, obs mode), learner settings |
| AFTERBURNER | machine, workers, RAM / GPU memory, the keep-order weights after each rollout |
| PACT | observation and action sizes; how much of the action the mask allows |
| DOCTRINE | the behaviour-cloning teacher |
| ATLAS | which tile, rotation and window an episode used; how many tiles a rollout covered; night starts |
| ARENA | worker start-up, episode scenario (start hour, wind, shift, moisture, alarm), reset / step time, reward terms, how it ended |
| EMBER | burned area, value lost, crown fire, peak fireline intensity, flame length, burning at the cutoff |
| VANGUARD | fleet, crews caught, helicopter flight, water, crew time, **order changes** (re-plans), time in each status per unit type |
| COMMANDER | BC progress and epochs; per rollout progress, speed, ETA, deadline; per update approx_kl, clip fraction, entropy, losses, explained variance, learning rate, epochs run |

A rollout block in `train.log` looks like this (smoke run, 2026-11-20):
```
COMMANDER   | rollout 2 of stage calm: 64 / 384 decisions (16.67 %), 4 decisions/s, elapsed 0.01 h, ETA 0.0 h, ...
ARENA       |   1 episodes finished: mean 63 decisions, return -15.45 (env units); endings {'escaped': 1}; ...
EMBER       |   burned 375.8 ha mean (max 376), value lost 5339 mean, crown fire in 0 episodes
VANGUARD    |   crews caught 0.00/episode, heli flight 110 min, water 7,100 L, order changes 76.0% of unit-decisions, ...
ATLAS       |   1 distinct tiles, 0 of 1 episodes started at night
AFTERBURNER |   RAM 7.3 / 7.7 GB; keep-order bonus mean 4.00 (min 4.00, max 4.00)
COMMANDER   |   last update: approx_kl 0.0141, clip fraction 0.062, entropy -49.35, ... epochs run 4/4; ...
```
What to look for:
- **Order changes:** the `nearest` teacher changes ~15 % of unit orders per decision. A policy far above that churns
  its units (D209); the smoke policy, cloned from only 64 samples, was at ~70-76 %.
- **Epochs run below 4 on most updates:** `target_kl` is stopping the updates.
- **Step or reset time climbing:** a slow worker.
- **A worker's crash:** the learner only reports a broken pipe; the cause and the scenario are in that worker's log.

How much is logged: `configs/training.yaml` → `logging`. `file_level: DEBUG` with `decision_every: N` adds a line
every N decisions (each unit's sector, mode and status). TensorBoard also gets `rollout/order_change_rate`,
`rollout/env_step_ms`, `rollout/env_reset_ms` and `train/keep_weight_mean`.

## The final models (2026-12-07)
Charbel's fine-tuning (Dec 5–7) produced R1 (PPO fine-tune), U1b (a **unit-centric actor** on R1's critic), B best (PPO on U1b) and the final commander L1 (a lookahead around R1). What each one is, the networks, the results with the baselines, the files and how to use them: [`FINAL_MODELS.md`](FINAL_MODELS.md). The viewer shows two of them as the two RL versions: **Original PPO (72 h)** (`full_3366240`) and **Fine-tuned (U1b)** (D246).

## Looking inside the trained network: the brain trace (D241)
The instructor (and the report) should be able to see *why* the commander sends a helicopter to sector D4, not only
that it does. `scripts/train_commander.py --explain experiments/<run>/model --tile chouf_01 --seed 13 --hour 9` plays
one fire with the model (`src/agents/_explain.py`) and writes `web/public/data/brain/<tile window>_<label>_s13.json.gz` (label `ppo` by default; the demo traces are e.g. `web/public/data/brain/val_chouf_01_09_v2_U1b_demo1207.json.gz`), which
the viewer's **Brain mode** plays in step with the episode of the same fire (recorded first with
`make_sample_episode.py --policy ppo:experiments/<run>/model --tile chouf_01 --seed 13 --start-hour 9`).

Per decision it records:

| What | How it is computed | Why it helps to explain |
|---|---|---|
| The input | the 14 channels of `obs["grid"]` (96 × 96), quantised to 8 bits | what the network actually saw: no more, no less |
| Activations | the outputs of conv 3×3 (the 8 strongest of 32 filters), the sector conv (64 × 8 × 8), the dense layers, the actor and critic hidden layers | how the picture is turned into a summary, layer by layer |
| Probabilities | `softmax` of each action dim's logits **after** the keep bonus and the env's mask | how sure the network is, and what it nearly chose |
| Saliency | \|∂ log π(chosen sector, chosen mode) / ∂ grid\|, summed over channels | where a change of the map would change this order most |
| Evidence shares | \|gradient × (input − its map mean)\| per grid channel, \|gradient × input\| per group of `vec` (time, wind, forecast, moisture, own status, other units), normalised to 100 % | which inputs the order leaned on. Against the map mean because a constant channel (the all-ones "seen" mask, the offset of elevation) acts like a bias: plain gradient × input credited "seen by drones" with 46 % of a helicopter's order in the first trace (2026-12-06) for carrying no information about *where* |
| Teacher's order | `get_policy(bc.teacher)` on the same observation | where the network still copies the rule and where it learned something else |
| Critic | V(s) / reward scale, the reward r, δ = r + γ V(s') − V(s), the GAE advantage (λ of the run), the return G | the exact numbers PPO's update would use for these orders |

Worked example of the critic numbers (γ = 0.99, λ = 0.95): V(s) = −0.40, r = −0.02 and V(s') = −0.35 give
δ = −0.02 + 0.99 × (−0.35) − (−0.40) = +0.0335: the five minutes went better than the critic expected, so PPO would make
these orders a little more likely (by at most ε = 20 % per update, the clip).

Two honesty checks run every time. `_Brain.check` stops the run if the traced order differs from `model.predict` (so the
explanation is of the real order), and the viewer compares every traced order with the episode's recorded decision
log. Saliency and gradient × input are standard first-order explanations: they say what the order is *sensitive* to,
not a full causal story (two inputs that matter only together can both look small). Report them as such.

**Both versions (D246).** The same command explains the unit-centric U1b: `_explain.py` then runs U1b's own head and catches its layers with forward hooks (conv 3×3 with x / y, sector conv, the crop around each unit, the unit vector, the sector scorer); there is no keep bonus to show. `--label U1b` names the model in the run id, `--spec val_chouf_01_09_v2` replays a frozen validation fire (the demo replays' fires) and `--run-id` names the trace after an existing episode:
```bash
uv run python scripts/train_commander.py --explain experiments/20261206-2145_unitnet_U1b_imitation/model.zip \
    --spec val_chouf_01_09_v2 --hour 9 --label U1b --run-id val_chouf_01_09_v2_U1b_demo1207
```
Why V(s) can sit far below the return G in the critic view: G is summed only up to the 6 h limit, while the critic learned a value that continues past it (a truncated episode is bootstrapped). On the Chouf demo fire at decision 70, G = −0.20 but V = −16.1 ≈ G + γ² V(s_T): the fire is still burning at 6 h, and the critic counts what it will still cost.

## 5. Run it
```bash
uv sync --extra rl --extra gis --extra speed                       # once
uv run python scripts/train_commander.py --smoke                   # 1-2 min plumbing check (tiny sizes)
git commit ...                                                     # the run folder records the commit (rule 3)
uv run python scripts/train_commander.py --seed 0                  # real run, ~3-6 h on the laptop
uv run tensorboard --logdir experiments                            # rollout/ep_rew_mean, ep_value_lost_mean, ep_escaped_mean, ...
uv run python -m src.eval.run_set --set val --policies nearest line_ahead ppo:experiments/<run>/model
```
Only `split="train"` tiles are opened during training. The model is judged on the **validation** set with the
baselines next to it (hard rule 2). The test set waits for `run_set --final`. PROJECT.md §7 asks for ≥ 5 seeds for a success claim; the first runs use the two training PCs, one 72-hour seed each
(seeds 0 and 1, D212), so their report states n = 2 (`docs/training-run/TRAINING_RUN_PLAN.md`).

## 6. Limits and open items
- No training result exists yet. Every number in `configs/training.yaml` is a 🔴 starting point; no number is
  written in the code.
- Workers: `n_envs: auto` uses all logical CPUs but 2, at most 12 (memory on 16 GB). GPU: PyTorch's CUDA 13.0 build needs an NVIDIA driver ≥ 580;
  with an older one it trains on the CPU (much slower). Check with
  `uv run python -c "import torch; print(torch.cuda.is_available())"`.
- A crashed run restarts from the beginning (no resume from a checkpoint yet), and the model is judged on validation
  only after the run, not during it.
- The PPO rollout stores float32 observations (≈ 1.6 GB at 12 × 256). The removed code's uint8/float16 buffer would
  allow larger rollouts if memory becomes the limit.
- **Training on other PCs** (D211): `deploy/training/package.ps1` builds one zip; on the PC `install.cmd` installs
  everything and measures the speed into `budget.decisions_per_s`, `train.cmd -Seed N` runs the 72 hours
  (`docs/training-run/SETUP_TRAINING_PC.md` and `TRAINING_RUN_PLAN.md`, also as PDF). `target_kl` is 0.15 for the joint action (0.03 stopped every update in its first epoch).
- **A 72-hour run cannot resume.** If the process dies, the checkpoints can still be evaluated, but training restarts
  from zero (resuming needs a new parameter on `train`: an architecture change). Run it on a machine that will not
  sleep or update (Windows Update, power plan).
- **Orders (D209).** The keep bonus start (4) was chosen on BC agreement, before any PPO run. Watch how often units
  change orders in the real run; if PPO never moves units, lower `network.keep_bonus_init`.
- The escape penalty placeholder (Phase 5) dominates the loss; calibrating it changes what the agent prioritises.
- Results may beat strong rules only by a little (§8.1). Report them honestly, with CIs.

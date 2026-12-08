# COMMANDER — technical reference

`src/agents/` · `scripts/train_commander.py` · settings `configs/training.yaml` (ALMANAC) · owner **A** · decisions
D168 (slot prepared), D207 (component built), D208 (learner fixes), D209 (current orders, new PACT imports), D210 (72-hour run budget) · stack: `--extra rl` (PyTorch + CUDA, SB3, sb3-contrib, TensorBoard).

## Responsibilities
**Does:** the training loop (behaviour cloning, then MaskablePPO through a curriculum), its worker processes, the
policy network, checkpoints, the training checks, and the loader that turns a checkpoint into a `Policy`.
**Does not:** simulate (ARENA and below), define observation or action shapes (PACT), write rule baselines (DOCTRINE),
judge results (VERDICT), record episodes (CHRONICLE). It never reshapes the reward: it trains on the env's own.

## Code map
| Path | Role |
|---|---|
| `src/agents/__init__.py` | package docstring: the modules and the seams |
| `src/agents/network.py` | `SectorCNN`: grid → conv 3×3 → conv kernel = stride = one sector → 8×8, + each slot's current order as a one-hot 8×8 channel → linear; vec → linear · private `_KeepOrderPolicy` (MaskablePPO policy + learned per-slot "keep the current sector" logit bonus, D209) |
| `src/agents/bc.py` | `collect_demonstrations` (teacher plays, uint8 grid, discounted returns) · `clone` (actor NLL + critic MSE, all epochs) · private `_fit` / `_split_holdout` (same loop + early stopping on held-out episodes, used by `train`, D208) |
| `src/agents/train.py` | `train(seed, name, smoke)`: override check → run folder → BC → one `SubprocVecEnv` per curriculum stage (run-wide linear lr decay, outcome logging, mask audit) → `model.zip` + checks |
| `src/agents/_runlog.py` | training logs (D213): `_setup` (per-process `.log` + `.jsonl`, rotated), `_log(component, event, message, **fields)`, `_LoggedEnv` (worker-side episode blocks + `info["episode_log"]`, crash tracebacks), `_RunLogCallback` (per-rollout blocks), `_LogWriter` (SB3 dumps → update lines) |
| `src/agents/loader.py` | `load_policy(path)` → `policy(obs, mask, fleet, rng)`, CPU, deterministic; `LOADERS["ppo"]` |
| `src/agents/_bc_kl.py` | private `_BCAnchoredPPO` (D226): MaskablePPO whose update adds β · KL(π_θ ‖ π_BC), π_BC = frozen copy after BC, β 0.5 → 0 over the first 20 % of the planned decisions (fine-tune, D235: constant β when `until` < 0, and any same-network policy as the reference); `train` = sb3-contrib 2.9's loop + that term; the copy is excluded from model.zip |
| `src/agents/_mdp.py` | private abstract MDP (D224): 405 states from 5 observation bands × 5 rule strategies, counted model → value iteration, batched ε-greedy Q-learning, tables saved as JSON and played through `LOADERS["mdp"]` (`train_commander.py --mdp`) |
| `src/agents/_explain.py` | private brain trace (D241, D246): `_explain(model, tile, seed, hour, label=, spec=, run_id=)` plays one scenario with a trained model on the CPU and writes, per decision, the 14 input channels, every layer's activations, each unit's sector / mode probabilities after the mask, the keep bonus, saliency (|∂ log π / ∂ input|), evidence shares (|gradient × (input − map mean)| per channel, |gradient × input| per `vec` group), the teacher's order, V(s), r, TD error, GAE advantage, return; plus the run's training story → `web/public/data/brain/<tile>_<label>_s<seed>.json.gz` (or `<spec>_<label>`, or `--run-id`) + `index.json` (with `label`, `scenario`, `map`, `ending`). Opens both actors: SectorCNN (`kind` "sector") and the unit-centric head (`kind` "unit", forward hooks on its own pass, D246) |
| `src/agents/_finetune.py` | private fine-tune mode with crash safety (D235): `_prepare` (run folder, sim-hash and reward-scale checks, `finetune.json`, `model_meta.json`), `_child` (fresh start or resume from `resume.json`: weights + Adam state + decision count, anchor from `anchor_policy.pt`, constant lr / entropy / β), `_Ckpt` (checkpoint every `checkpoint_minutes` of active time, temp name + rename, nothing deleted), `_supervise` (restart after a non-zero exit, `restarts.json`, `_give_up` after 5 restarts or 2 crashes within 10 min) |
| `scripts/train_commander.py` | entry script (`--seed`, `--name`, `--smoke`, `--mdp`, `--learnability`, `--finetune <variant>` with `--start`, `--anchor`, `--supervise`, `--finetune-smoke`, `--finetune-resume RUN`, `--explain MODEL --tile T --hour H`), `__main__` guard for Windows workers |
| `configs/training.yaml` | every hyper-parameter, the curriculum stages and the smoke sizes (read with `read_config_file`) |

## Interfaces
Public names (locked, `architecture.lock.json`): `train`, `load_policy`, `SectorCNN`, `clone`, `collect_demonstrations`.
What it uses from other components (all inside `depends_on`):

| Seam | Where | Contract |
|---|---|---|
| Environment | `WildfireEnv(config_overrides, split="train", map_source)` | Gymnasium; `obs = {"grid": f32[14,n,n], "vec": f32[208]}` (n = W/2); `MultiDiscrete(ACTION_NVEC)` (26 dims); `action_masks()` → bool[875]; 6 h → `truncated` |
| Settings | `load_config()`, `read_config_file("training")` | the sim config (saved in the run folder) + the training file (outside the sim hash) |
| Run folder | `new_run_dir(name, cfg, seed)` | config (with a `training` block), seed, commit, sim version |
| Workers | `single_threaded_workers()` | called before the first `SubprocVecEnv` |
| Teacher / re-entry | `get_policy(name)`, `Policy`; `LOADERS["ppo"]` | teacher = any registered policy; a model is played as `ppo:<run>/model` |
| Shapes | `GAMMA`, `SECTORS_PER_SIDE`, `N_SLOTS`, `VEC_GLOBAL_FIELDS`, `VEC_UNIT_FIELDS` | γ = 0.99; the sector conv size; where each slot's current sector and status sit in `vec` (order map + keep bonus, D209) |

## Diagrams
```mermaid
flowchart LR
  TCFG["configs/training.yaml<br/>(ALMANAC)"] --> TRAIN["train()"]
  TRAIN --> RUN["new_run_dir<br/>(LOGBOOK)"]
  TRAIN -->|"per stage: env_overrides"| ENVS["N × WildfireEnv(split='train')<br/>SubprocVecEnv + VecMonitor"]
  PAR["single_threaded_workers()<br/>(AFTERBURNER)"] --> ENVS
  TEACH["get_policy(teacher)<br/>(PACT → DOCTRINE)"] --> BC["collect_demonstrations → clone"]
  ENVS --> BC
  BC --> PPO["MaskablePPO.learn<br/>(SectorCNN)"]
  ENVS <-->|"obs, masks, reward / actions"| PPO
  PPO -->|"model.zip, checkpoints/, tb/,<br/>bc.json, stages.json, training_check.json"| RUN
```
Training: BC on the first stage's envs, then one PPO `learn` call per stage on fresh envs. Private helpers in
`train.py`: `_check_overrides` (every curriculum key must exist in `configs/*.yaml`, checked before the run folder is
made), `_resolve_n_envs` (`auto` = logical CPUs − `reserve_cpus`, capped at `max_envs`), `_RunLinearSchedule` (one linear decay over all
stages, picklable into `model.zip`), `_EpisodeStats` (TensorBoard `rollout/ep_<key>_mean` for value_lost, burned_ha,
escaped, crews_caught, flight_min, fire_out; SB3 itself logs only reward and length), `_MaskAudit`, `_reload_check`.
`collect_demonstrations` re-reads every env's fleet after each reset, so the teacher is right with the fleet sampler on.

```mermaid
flowchart LR
  CKPT["experiments/&lt;run&gt;/model.zip"] --> LOADER["load_policy<br/>(src/agents/loader.py)"]
  LOADER -->|"LOADERS['ppo']"| GET["get_policy('ppo:&lt;path&gt;')<br/>(PACT)"]
  GET --> EVAL["run_set --set val<br/>(VERDICT, baselines next to it)"]
  GET --> REC["recording · live stream<br/>(CHRONICLE · BEACON)"]
  CHECK["training_check.json"] -->|"read as a file"| ACC["acceptance.py training rows<br/>(VERDICT)"]
```
After training: the model re-enters the system as a policy and is treated exactly like a rule baseline.

## Data and state
Per run in `experiments/<stamp>_<name>/`: `config.yaml` (sim config + `training`), `seed.txt`, `commit.txt`,
`sim.txt`, `bc.json` (teacher, samples, losses, agreement per epoch), `stages.json` (decisions done vs planned, seconds, decisions/s, stopped at the budget hours,
per stage), `training_check.json`, `logs/` (`train.log`, `worker_<k>.log` + `.jsonl`, D213), `model.zip` (gitignored, `*.zip`), `checkpoints/` and `tb/` (gitignored). In memory:
BC samples (~130 kB each, uint8 grid), PPO rollout (n_envs × 256 decisions, float32, ≈ 1.6 GB at 12 envs).

## Performance
Budget (PROJECT.md §15, D89): **training ≥ 75 decisions/s incl. learning at W 192**, reported with date and machine
(`training_check.json` → acceptance row). Not measured yet with this code. One env runs at 13.5–18.4 decisions/s
since Batch 1 (2026-11-11), so 12 workers give ~160–220 at best, before learning time. Smoke runs (2 envs, tiny
batches, CPU) report ~4 decisions/s: not a measurement, and `acceptance.py` ignores smoke runs for the speed row.
On a laptop whose NVIDIA driver is older than CUDA 13.0 (e.g. 560.94 → CUDA 12.6), PyTorch's cu130 build falls back to
the CPU (`device: auto`); update the driver (≥ 580) before a real run.

Lessons measured with the removed code (commit `ef67fee`): one BLAS thread per worker is required on 16 GB Windows
laptops; uint8/float16 rollout storage cut the buffer from ~3.5 GB to ~1.5 GB at 14 × 512 (not used yet: n_steps 256
keeps float32 within memory); several envs per worker left fewer cores idle at the lockstep barrier.

## Configuration
`configs/training.yaml`: `env` (n_envs auto = CPUs − reserve_cpus 2, at most max_envs 12, map_source tiles, device auto) · `network`
(separate actor / critic SectorCNN `share_features_extractor: false`, head activation `relu`, D208; `keep_bonus_init` 4.0 🟡, D209) · `ppo`
(reward_scale `auto`: measured as 1 / std of the teacher's return-to-go before PPO, applied by the private `_ScaleReward` wrapper outside `VecMonitor`, D223 (was 0.05, D208); lr 3e-4 / 1e-4 after BC, linear decay over the whole run to lr_final_fraction 0.1, n_steps 256, batch 512, 4 epochs,
GAE 0.95, clip 0.2, entropy 0.002 → 0.0005 over the run (D226), KL penalty towards BC β 0.5 → 0 over 20 % (D226), vf 0.5, grad-norm 0.5, target KL 0.15 for the joint action, D211) · `bc` (teacher nearest, 12,000 samples, 8
epochs, value weight 0.5) · `budget` (72 h × `decisions_per_s` 75 = 19.44 M decisions, stop at 72 h, D210) · `curriculum` (calm 10 % → windy 20 % → full 70 % of the budget, each with `env_overrides`) · `checks`
(reload_decisions 5, stage_seed_stride 1000) · `evaluation` (12 val-v2 fires every 25k decisions next to nearest / do-nothing, D223) · `health` (flags, D223) · `mdp` (D224) · `learnability` (30-min check) · `finetune` (D235: source run, start model, anchor, stage, decisions, checkpoint minutes, supervisor limits, variants R1–R3, smoke) · `logging` (levels, episode / decision cadence, rotation, D213) · `smoke`. No number is written in the code. All 🔴; values and reasons in `docs/knowledge/assumptions.md` (Learning).

## Tests
`tests/test_finetune_doctrine.py` (D233, D235): doctrine's two rules, the supervisor's give-up rule, the atomic write,
constant β with another anchor policy. `tests/test_agents.py` (skipped without the `rl` extra): one feature cell per sector; discounted returns use `GAMMA`;
mask check; toy pipeline (demonstrations → BC losses fall → PPO steps with 0 masked actions → run-wide lr schedule +
outcome logging inside `learn` → save → reload identical → `load_policy` returns an allowed `int64[26]`); the lr decays
once over the run, not per stage; a misspelt curriculum key stops the run (and the committed curriculum passes);
`n_envs: auto` leaves CPUs for the learner; D208 reward scale + separate ReLU heads, BC early stopping; D209 order map marks each present unit's current sector (checked against the env's units), the keep bonus sits only at those logits and is trained. End to end (2026-11-18): `--smoke` ran all stages with 0 masked actions and
an identical reload, and `run_set --set val --limit 2` played the smoke model through `ppo:<run>/model` next to
`nearest`. `tests/test_architecture.py`: the component is built inside its
declared imports and `LOADERS["ppo"]` points at the loader; a trained model plugs in with one loader line.

## Change recipe
- A number (learning rate, stage length, network size): `configs/training.yaml` + its row in `assumptions.md` + §16.
- A curriculum stage: one more entry under `curriculum` (`env_overrides` are ordinary `load_config` overrides).
  Never override `reward` there: the critic would learn a different target per stage.
- Another teacher: `bc.teacher` = any name of `policy_names()`.
- Another algorithm or network: a private change inside `src/agents/`; a new public name is an architecture change
  (`/architecture-change`). Keep `load_policy` returning the policy interface.
- After any change: `/component-docs`, `docs/how-training-works.md`, `/docs-sync`.

## Brain trace (D241)
`_explain.py` opens the trained network for the viewer's Brain mode. `_Brain` repeats `_KeepOrderPolicy`'s forward pass
module by module (conv 3×3 → sector conv → order map → dense → actor MLP → logits + keep bonus → mask → log-softmax per
action dim; critic CNN → MLP → V) and keeps every intermediate. `_Brain.check` compares the traced arg-max with
`model.predict(deterministic=True)` on **every** decision and stops on a difference, so the trace explains the order the
model really gave. Saliency: one backward pass per decision, one batch row per present unit, of log π(sector) + log π(mode)
of its chosen order. GAE uses `GAMMA` and the run's `ppo.gae_lambda`; V is divided by the run's reward scale, so V, r, δ, A
and G are all in env reward units. It reads the run folder (config, `bc.json`, `stages.json`, `eval.jsonl`,
`logs/train.jsonl`, `training_check.json`, `reward_scale.json`) for the training story. It imports nothing new: the
names it uses (`WildfireEnv`, `get_policy`, `GAMMA`, `Channel`, `N_SLOTS`, `SECTORS_PER_SIDE`, `VEC_*_FIELDS`,
`CONTRACT_VERSION`) were already in the lock's `uses`, so the lock is unchanged. The test tiles are refused (only the
train and val splits are searched). Tests: `tests/test_brain_trace.py` (GAE by hand, 8-bit encoding, evidence shares;
end to end with `WILDFIRE_BRAIN_MODEL`).

**Unit-centric models (D246).** For U1b / B (`_unitnet._UnitPolicy`) `_Brain.kind` is "unit": `_forward_unit` calls the head's own `forward` and catches `trunk[1]` (conv1), `sector_net`, `crop_fc`, `unit_net` and `score_out[2]` with forward hooks, removed after each pass, so the trace can never drift from the network. Per-unit layers are averaged over the present units; the keep bonus is zero (this actor has none) and the held sector comes from `vec`. `_reward_scale` follows `finetune.json` and the config's `start_model` when a run folder has no reward_scale.json (U1b → R1). Models load with `loader._LIGHT` (inference only, no 1.3 GB rollout buffer).

## Pause-aware budget (D229)
`_clock.py` `_RunClock`: active seconds = `time.monotonic()` since the run started − `paused_s` read from
`<run>/pause_ledger.json` (`budget.pause_file`, written by SENTRY, D228). `_Deadline(budget_s, clock)` asks
`clock.past(budget_s)`, which re-reads the file before answering yes; `_runlog._RunLogCallback` takes the same clock
for elapsed / speed / ETA / `deadline_h` / `paused_h`; `training_check.json` adds `paused_hours`. COMMANDER only
reads the file and imports nothing from FLEETWATCH. Tests: `tests/test_run_clock.py`.

## Known limits and next steps
No trained model yet: the first real runs are two 72-hour seeds (0 and 1) on the two training PCs (D212; §7 asks for
≥ 5 seeds, so their report states n = 2), then their validation evaluation next to the baselines.
A run cannot resume from a checkpoint (it would need a new parameter on `train`, an architecture change); a crashed
run restarts. Episodes are drawn at every reset from the 62 train tiles, so a 72-hour run (≈ 480k episodes, D210) never runs out or
repeats; the run is planned in decisions and stopped at `budget.hours` if the machine is slower. No periodic validation during training: the model is judged once, after the run, with `run_set`.
The escape penalty is a placeholder and 58 % of every policy's loss (D207). The rollout buffer is float32. Behaviour
cloning does not bootstrap truncated episodes.

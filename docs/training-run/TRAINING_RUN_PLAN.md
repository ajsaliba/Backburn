# Training run plan: two PCs, starting tonight (Fri 20 Nov 2026)

**For:** the team (A and B). This is the one page to follow from tonight until the results are in the report. How
to install a PC: [SETUP_TRAINING_PC.md](SETUP_TRAINING_PC.md). Why the training is designed this way:
[../how-training-works.md](../how-training-works.md).

> **Update 2026-11-24: the sim-v3 runs.** The 20 Nov plan below is superseded by a new start from tag **`sim-v3.1`** (sim-v3 + the speed)
> (branch `phase5/rules`, Phase 5 rules and reward, contract v3, training settings D223/D226;
> [`../audit/simv3/PHASE5_REPORT.md`](../audit/simv3/PHASE5_REPORT.md) §3). Changed for these runs:
> 1. **One speed for both PCs.** PC 2 (Antonios) first measures its speed: `install.cmd` (its 30-min calibration
>    prints `budget.decisions_per_s`). Then `budget.decisions_per_s` = the slower PC's value × 0.95 is committed and
>    tagged **`sim-v3.1`** (= `python-sim-v3.1.0`; `sim-v3` stays), and the package is built from it (`deploy\training\package.ps1`).
> 2. **Install with `install.cmd -SkipCalibration` on both PCs,** so the committed value stays and both seeds follow
>    the same plan (stages, learning-rate and KL schedules end inside 72 h).
> 3. Then `train.cmd -Seed 0` (PC 1) and `train.cmd -Seed 1` (PC 2). What to check at 6 h and 12 h: report §3.

## The plan in one table

| | PC 1 | PC 2 |
|---|---|---|
| Seed | **0** | **1** |
| Command | `train.cmd -Seed 0` | `train.cmd -Seed 1` |
| Length | 72 h (stops by itself) | 72 h (stops by itself) |
| Speed | sim-v3 runs: the committed `budget.decisions_per_s` (slower PC × 0.95), `install.cmd -SkipCalibration` | same |
| Result | `results\<time>_commander.zip` | `results\<time>_commander.zip` |

Both PCs run the same code (the same zip) and the same settings, with different seeds. With two PCs that is **two
trained models**, each with the full three days (decision D212, proposed).

## Timeline

| When | What | Who |
|---|---|---|
| **Fri 20 Nov, before 19:00** | build the package on the main PC (below), copy the zip to both PCs | A |
| **Fri 20 Nov, 19:00-20:30** | on both PCs at the same time: prepare (driver, sleep, updates), unzip, `install.cmd` (~1 h incl. the 30-min speed calibration) | A + B |
| **Fri 20 Nov, by ~21:00** | `train.cmd -Seed 0` on PC 1, `train.cmd -Seed 1` on PC 2; write down the start time and the "ends by" time each window prints | A + B |
| **Fri 20 Nov, start + 1 h** | first check (list below) | A |
| **Sat 21, Sun 22 Nov** | check twice a day (morning, evening): window still running, TensorBoard curves, disk | A + B |
| **Mon 23 Nov, ~21:00** | runs end by themselves; each PC packs `results\<run>.zip` | - |
| **Mon 23 / Tue 24 Nov** | copy both zips to the main PC, unzip into `experiments\`, evaluate on the validation set with the baselines | A |
| **Tue 24 - Sun 29 Nov** | report: both seeds, baselines next to them, honest about what did and did not improve | A + B |

The build deadline (Sun 22) is met by the code. The runs finish inside the report week (Nov 23-29), which is when
the results are needed.

## Tonight, step by step

### On the main PC (once, ~5 minutes)
1. Optional but best: commit the current work, so the runs record a clean commit hash.
2. Build the package in a terminal at the repository root (command below). It writes
   `dist\backburn-training-<release>-<commit>.zip` (~53 MB) and its `.sha256`.
3. Copy the zip (and the `.sha256`) to both PCs. **Keep a copy of this zip**: it is the exact code of both runs.

```
powershell -ExecutionPolicy Bypass -File deploy\training\package.ps1
```

### On each training PC
Follow [SETUP_TRAINING_PC.md](SETUP_TRAINING_PC.md), steps 1-4. In short:
1. Driver ≥ 580 (`nvidia-smi`), sleep **Never**, plugged in, Windows Update **paused for 1 week**.
2. Unblock the zip, extract to `C:\wildfire\`.
3. `install.cmd` and wait for `Done` (about 1 hour).
4. `train.cmd -Seed 0` (PC 1) or `train.cmd -Seed 1` (PC 2). Leave the window open.

## Checks

### One hour after the start
- [ ] The window is still printing tables; no `Traceback` or `Error`.
- [ ] Behaviour cloning is done: `experiments\<run>\bc.json` exists. Check `agree_dim` of the `best` epoch: it
      should be well above the first epoch's.
- [ ] `nvidia-smi` lists a `python` process using the GPU.
- [ ] Task Manager: memory below ~90 %. If it is higher, stop (Ctrl+C), set `n_envs` lower in
      `configs\training.yaml` and start again.
- [ ] In the log, "Early stopping at step 0" should be rare. If it appears on most updates, write it down for the
      report (the policy is moving fast against `target_kl` 0.15). Don't restart for it.
- [ ] TensorBoard (`tensorboard.cmd`, <http://localhost:6006>) shows `rollout/ep_rew_mean`.
- [ ] In `experiments\<run>\logs\train.log`, the VANGUARD line of the latest rollout says "order changes
      …% of unit-decisions". Near the teacher's ~15 % is good. Far above it (e.g. > 50 %) means units are re-planned
      all the time: write it down for the report.

### Twice a day
- [ ] The window is still running and its last line is recent.
- [ ] `rollout/ep_rew_mean` is trending up, or at least flat. `ep_escaped_mean` and `ep_value_lost_mean` are not
      climbing.
- [ ] Free disk > 10 GB.
- [ ] The PC did not reboot (check the uptime in Task Manager → Performance).

## If something goes wrong

| What happened | What to do |
|---|---|
| The PC rebooted or the window closed | A run **cannot resume**. Start again with `hours:` in `configs\training.yaml` set to the hours left until Mon 23 Nov ~21:00 (e.g. 48 after a crash 24 h in), so both runs still end on time. Write it down: it is a shorter run. |
| `Traceback` / the run stopped with an error | The cause is at the end of `experiments\<run>\logs\train.log`, or of a `worker_<k>.log` if a simulator worker crashed ("crashed in env.step", with the scenario). Keep the whole `experiments\<run>\` folder (`collect.cmd` packs it). Restart as above. |
| Memory full / PC unusable | Stop, lower `n_envs` (e.g. 8, then 6), start again (shorter `hours:` as above). |
| One PC much slower than the other | Nothing to do: each PC measured its own speed, and both stop at 72 h. The slower one sees fewer decisions; `training_check.json` records how many. |
| The GPU is not used | `install.cmd` stops before training if PyTorch cannot see the GPU; if it shows up anyway, update the driver and reinstall. |

## After the runs: evaluate and report
On the main PC, for each run (always with the baselines next to it, hard rule 2):
```
uv run python -m src.eval.run_set --set val --policies nearest line_ahead ppo:experiments/<run>/model
```
- Report **both seeds**, each next to the baselines, with the 95 % confidence intervals `run_set` prints. Also say
  how far apart the two seeds are.
- **Say plainly that the result rests on 2 seeds.** PROJECT.md §7 asks for ≥ 5 seeds for a success claim; two seeds
  can show whether the commander learns, not a firm ranking. If RL does not beat the rules, report that too (hard
  rule 5).
- Each run folder holds its config, seed, commit (`+pkg…` = the package's file hash), `training_check.json` (speed,
  masked actions, save/reload check) and `machine.json` (benchmarks need date + machine).
- The test set waits for the final evaluation (`run_set --final`), once, after the model is chosen on validation.

## The alternative not taken
**Four seeds of 36 hours,** two runs back to back on each PC, would give more seeds but half the training per model.
The earlier 30-minute learnability check (2026-11-11) did not learn at all, so the time per model is the bigger risk.
To switch: `hours: 36` in `configs\training.yaml` on both PCs, then seeds 0 and 2 on PC 1 and seeds 1 and 3 on PC 2,
one after the other.

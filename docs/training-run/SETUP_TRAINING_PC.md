# Setting up a training PC (Wildfire commander)

**For:** whoever sets up and looks after one of the two training PCs. **Time:** about 1 hour of setup, then 72 hours
of training that needs no attention. **Plan for the two PCs:** [TRAINING_RUN_PLAN.md](TRAINING_RUN_PLAN.md).

> **Update 2026-11-24: the sim-v3 runs.** The 20 Nov plan below is superseded by a new start from tag **`sim-v3.1`** (sim-v3 + the speed)
> (branch `phase5/rules`, Phase 5 rules and reward, contract v3, training settings D223/D226;
> [`../audit/simv3/PHASE5_REPORT.md`](../audit/simv3/PHASE5_REPORT.md) §3). Changed for these runs:
> 1. **One speed for both PCs.** PC 2 (Antonios) first measures its speed: `install.cmd` (its 30-min calibration
>    prints `budget.decisions_per_s`). Then `budget.decisions_per_s` = the slower PC's value × 0.95 is committed and
>    tagged **`sim-v3.1`** (= `python-sim-v3.1.0`; `sim-v3` stays), and the package is built from it (`deploy\training\package.ps1`).
> 2. **Install with `install.cmd -SkipCalibration` on both PCs,** so the committed value stays and both seeds follow
>    the same plan (stages, learning-rate and KL schedules end inside 72 h).
> 3. Then `train.cmd -Seed 0` (PC 1) and `train.cmd -Seed 1` (PC 2). What to check at 6 h and 12 h: report §3.

The package (`wildfire-training-….zip`) holds everything needed to train the wildfire commander on a PC that has
nothing installed: the simulator, the 65 map tiles, the trainer and the scripts below. One run trains one model for
**72 hours, day and night**, then packs the results to copy back.

## What the PC needs

| | Minimum | Why |
|---|---|---|
| System | Windows 10/11 64-bit (or Linux x86-64) | |
| GPU | NVIDIA, driver **580 or newer** | PyTorch's CUDA 13.0 build; without it the learner runs on the CPU (much slower) |
| CPU | 8+ threads (14+ is better) | one simulator per thread minus 2, at most 12 |
| RAM | 16 GB (32 GB comfortable) | 12 simulators (~0.3 GB each) + rollout (~1.6 GB) + behaviour-cloning samples (~1.5 GB) |
| Disk | 25 GB free | packages ~6 GB, checkpoints ~2 GB, logs |
| Internet | during installation only | Python and the packages (~3 GB) are downloaded once |

Nothing else needs to be installed first: no Python, no git and no admin rights. The installer fetches everything.

| PC | Seed | Command |
|---|---|---|
| **PC 1** | 0 | `train.cmd -Seed 0` |
| **PC 2** | 1 | `train.cmd -Seed 1` |

Two PCs, two seeds. The same seed on both PCs would train the same model twice.

---

## Windows

### 1. Prepare the PC (5 minutes, once)
1. **NVIDIA driver:** open a terminal (Win + R → `cmd`) and run `nvidia-smi`. The "Driver Version" must be **580 or
   newer**. If it is older, or the command is missing, install the latest driver from
   <https://www.nvidia.com/Download/index.aspx> and reboot.
2. **Power:** Settings → System → Power → *Screen and sleep*: set "When plugged in, put my device to sleep" to
   **Never**. Keep a laptop **plugged in** with its lid open (or set "closing the lid" to *Do nothing*).
3. **Windows Update:** Settings → Windows Update → **Pause updates for 1 week**, so the PC does not restart in the
   middle of the run.
4. Close heavy programs (games, browsers with many tabs): the training uses all CPU threads and most of the RAM.

### 2. Copy and unpack the package
1. Copy `wildfire-training-….zip` to the PC (USB stick, shared drive or download).
2. Optional: compare its SHA-256 with the `.zip.sha256` file next to it. In PowerShell, run
   `Get-FileHash .\wildfire-training-….zip`.
3. **Right-click the zip → Properties → tick "Unblock" → OK.** If you skip this, Windows marks every file as
   "from the internet".
4. Extract it to a **short path**, for example `C:\wildfire\`. You then have `C:\wildfire\wildfire-training-…\`
   containing `install.cmd`, `train.cmd`, `SETUP_TRAINING_PC.md`, `src\`, `configs\`, `data\` and so on.

### 3. Install (about 45-60 minutes, once)
Double-click **`install.cmd`**, or run it from a terminal opened in that folder. If Windows SmartScreen asks, choose
*More info → Run anyway*. The installer:

1. checks the machine (CPU threads, RAM, disk, GPU driver);
2. installs **uv** (Python manager, into your user folder), **Python 3.11** and the exact package versions of
   `uv.lock` (PyTorch with CUDA, Stable-Baselines3, sb3-contrib, Numba);
3. checks that PyTorch sees the GPU;
4. runs the trainer's and the simulator's tests, then a 2-minute end-to-end training (`install_check`);
5. **calibrates the speed:** a real 30-minute training run measures how many decisions per second this PC does,
   and writes that into `configs\training.yaml` (`budget.decisions_per_s`), so the 72-hour plan fits this PC.

It ends with `Done` and the number of decisions planned. Everything it printed is in `logs\install_report.txt`.

| If it says | Do this |
|---|---|
| `driver … is older than 580` / `PyTorch does not see the GPU` | update the NVIDIA driver, reboot, run `install.cmd` again |
| `need >= 25 GB free disk` | free space, or unpack to another drive |
| `less than 16 GB RAM` | before training, set `n_envs: 6` under `env:` in `configs\training.yaml` |
| `uv installer failed` | check internet / proxy, run `install.cmd` again |
| `too few decisions measured to trust` | run `install.cmd -CalibrationHours 1` |
| no GPU at all, still want to train | `install.cmd -AllowCpu` (the learner runs on the CPU, slowly) |

Running `install.cmd` again is safe. Steps that are already done finish quickly.

### 4. Train (72 hours)
Open a terminal in the package folder (in Explorer: click the address bar, type `cmd`, Enter) and run the command
for **this PC** (table above):

```
train.cmd -Seed 0          (PC 1)
train.cmd -Seed 1          (PC 2)
```

- **Startup:** the window prints the plan (hours, decisions per second, end time).
- **Phase 1, behaviour cloning:** about 5-10 minutes of copying the `nearest` rule.
- **Phase 2, PPO:** the curriculum `calm` → `windy` → `full`, which takes the rest of the 72 hours.
- **Logging:** a table every few minutes, also written to `logs\train_seed<N>_<time>.log`. The detailed logs are
  in `experiments\<run>\logs\`:
  - `train.log`: the learner, one block per rollout;
  - `worker_<k>.log`: each simulator, one block per episode.

  Each line names the part of the system it is about (ARENA, EMBER, VANGUARD, COMMANDER, ...). If the run
  stops, the reason is at the end of `train.log` or of a `worker_<k>.log`.
- **Watching:** double-click **`tensorboard.cmd`** and open <http://localhost:6006>. Look at:
  - `rollout/ep_rew_mean`: should rise;
  - `rollout/ep_value_lost_mean` and `ep_escaped_mean`: should fall;
  - `train/approx_kl`: mostly below 0.15.
- **Leave it alone:** don't close the window. Ctrl+C stops the run, and **a stopped run cannot resume**: it starts
  again from zero. The PC may lock its screen; that's fine.
- **Ending:** after 72 hours the run stops by itself, even if the planned decisions are not all done. It saves the
  model and packs the results.

### 5. Collect the results
When training ends, `train.cmd` writes **`results\<run>.zip`** (about 50-150 MB). It contains:
- the model (`model.zip`);
- the config, seed and commit;
- `bc.json`, `stages.json`, `training_check.json`;
- the training log, the detailed logs (`logs\`), the TensorBoard logs and a description of the machine.

Copy it back to the main PC and unzip it into the project's `experiments\` folder.

- Pack again or include checkpoints: `collect.cmd` (newest run) or `collect.cmd -WithCheckpoints` (adds ~1.8 GB).

---

## Linux (Ubuntu or similar)
Same steps in a terminal. Run the training inside `tmux`, so closing the terminal or SSH does not stop it:

```
sudo apt install -y unzip curl tmux        # if missing
unzip wildfire-training-….zip -d ~/wildfire
cd ~/wildfire/wildfire-training-*
bash install.sh                            # options: --allow-cpu, --skip-calibration
tmux new -s train
bash train.sh --seed 0                     # PC 2: --seed 1
# results: results/<run>.tar.gz
```

Leave tmux with Ctrl+B then D (training keeps running); come back with `tmux attach -t train`.

---

## Good to know
- **What decides the run length:** `configs/training.yaml` → `budget.hours` (72) × `budget.decisions_per_s`
  (written by the calibration). To run shorter, change `hours:` before `train.cmd`.
- **Which episodes it trains on:** every episode is new: a random one of the 62 training tiles of Lebanon, a random
  ignition, wind, moisture, start hour (about 45 % of the time is night, with helicopters grounded) and fleet. The
  validation and test regions (Bentael, Damour, Horsh Ehden) are never used for training.
- **Traceability:** each run folder records `commit.txt`. A PC without git takes it from `BUILD_INFO.json` (commit,
  "+dirty" if the package was built from uncommitted work, and a hash of the shipped files). Keep the zip you
  installed from: it is the exact code of the run.
- **Disk use during a run:** about 2 GB (checkpoints every 500k decisions, 45.6 MB each) plus TensorBoard logs.
- **Explanations:** `docs\how-training-works.md` covers the network, the reward, the curriculum and why.

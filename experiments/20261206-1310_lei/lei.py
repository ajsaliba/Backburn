"""PPO-LEI (D239): PPO + lookahead expert iteration. One call = one round k, with the written gates and STOP rules.

    cd <repo>
    .venv/Scripts/python experiments/20261206-1310_lei/lei.py --round 1            # start, and resume after a crash
    .venv/Scripts/python experiments/20261206-1310_lei/lei.py --round 1 --smoke --out experiments/<stamp>_lei_smoke

Round k, from model M_{k-1} (M_0 = R1; M_1 for round 2), plan: docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md §1:
  a) play:    the lookahead with M_{k-1} (R1's val lookahead.py, IMPORTED unchanged: same candidates, same 2-interval
              clone rollouts, same r1 + γ r2 + γ² V score) plays 150 calm + 150 windy training fires (the 72 h run's
              stage settings, train tiles only, seeds new per round). Every decision is kept: observation, mask, the
              chosen order, and the discounted return-to-go G (× reward scale = critic units; at the 6 h limit the tail
              γ^n·V(last state) of M_{k-1}'s critic is added, as PPO bootstraps a truncation). One file per episode in <out>/checkpoints/ (gitignored); a restart skips finished ones.
  b) distill: a copy of M_{k-1} fitted to the lookahead: −log π(a_lookahead|s) + 0.1·KL(π‖π_{k-1}) + 0.5·(V−G)²;
              held-out = every 10th episode; the epoch with the lowest held-out −log π is kept (D208) → D_k.
              Runs in its own process on the learner device; a CUDA crash is retried once on the CPU.
  c) PPO:     the crash-safe fine-tune (src/agents/_finetune.py: supervisor, checkpoints, resume, learner device with
              CPU fallback, D240), variant R1 (β 0.1, lr 1e-4, ent 0.002), stage full, start + anchor = D_k, 2.5 h.
  d) score:   all 60 val-v2 fires: D_k, M_k and R1 alone (validate_training.py; R1 must reproduce its earlier
              numbers exactly = the code/simulator did not change), the lookahead with M_k (R1's lookahead.py,
              unchanged, --model); paired 95 % t-intervals vs nearest, line_ahead, R1, lookahead(R1), do-nothing.
  gate:       pass if M_k − R1 ≥ +0.05 OR lookahead(M_k) − lookahead(R1) ≥ +0.03 (means over the scored fires).
Before every step: RAM ≥ 2 GB, disk ≥ 20 GB, test-set files unchanged (sha256 + git), check_architecture.py and
check_contract_sync.py pass, not past the deadline. During PPO (every 30 s): no health flag, no NaN/inf, no loss
> 100 × the median of its first 5 updates. Any failure → STOPPED_<time>.md, a commit, exit 2; the next call refuses
to run until `--after-stop-ok` (a human decided). A finished round writes LEI_ROUND_<k>.md + LEI_GATES.md, commits,
tags lei-round<k> (local, never moved) and exits 0: the human gives the next "go".
State: <out>/state.json (resume), log: <out>/lei.log, progress: <out>/status.json.
"""

from __future__ import annotations

import argparse
import copy
import csv
import ctypes
import datetime as dt
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
HERE = Path(__file__).resolve().parent
PY = sys.executable

import numpy as np  # noqa: E402

RUN = ROOT / "experiments" / "20261125-1532_commander"
R1_MODEL = ROOT / "experiments" / "20261205-1818_finetune_R1" / "model.zip"
LOOKAHEAD = ROOT / "experiments" / "20261206-0016_sweep_R1_lookahead_val_v2" / "lookahead.py"
BASE = "experiments/20261205-1300_validation_val_v2_baselines/episodes.csv"
REF = {"nearest": (BASE, "nearest"), "line_ahead": (BASE, "line_ahead"), "do_nothing": (BASE, "do_nothing"),
       "R1": ("experiments/20261206-0016_sweep_R1_val_v2/episodes.csv", "R1"),
       "LA(R1)": ("experiments/20261206-0016_sweep_R1_lookahead_val_v2/episodes.csv", "lookahead")}  # fmt: skip
TEST_FILES = ("configs/test_set.yaml", "configs/test_v2_set.yaml")
DOCS = ROOT / "docs" / "audit" / "fine_tuning"
DEADLINE = dt.datetime(2026, 12, 7, 6, 30)  # nothing new starts after Monday 06:30 (plan §3)
TRAILER = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"

FULL = {
    "play_calm": 150, "play_windy": 150,  # 🔴 a)
    "play_workers": 7,  # team 2026-12-06 (round 1 go): 7. Measured ~1.05 GB per worker; 8 → 0.25 GB RAM left, 7 → 1.3, 6 → 3.2
    "distill_epochs": 8, "distill_lr": 1e-4, "distill_batch": 256, "distill_kl": 0.1, "distill_vcoef": 0.5,
    "held_every": 10,  # 🔴 b)
    "ppo_hours": 2.5, "ppo_ckpt_min": 30, "ppo_eval_every": 50000, "learner": "cuda",  # 🔴 c) (D240 CPU fallback)
    "val_limit": None, "val_workers": 8, "timeout_validate_min": 45, "timeout_lookahead_min": 75,  # d)
    "gate_policy": 0.05, "gate_lookahead": 0.03, "stop_drop": 0.15, "explode": 100.0, "ram_gb": 2.0, "disk_gb": 20.0,
}  # fmt: skip
SMOKE = {**FULL, "play_workers": 8, "play_calm": 4, "play_windy": 4, "distill_epochs": 2, "ppo_hours": 0.08, "ppo_ckpt_min": 1.5,
         "ppo_eval_every": 2560, "val_limit": 4}  # fmt: skip

_P: dict = {}  # play-worker globals


# ----------------------------------------------------------------------------------------------------------- helpers
def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Driver:
    """State, log, checks and the STOP procedure of one round."""

    def __init__(self, out: Path, k: int, smoke: bool):
        self.out, self.k, self.smoke = out, k, smoke
        self.cfg = SMOKE if smoke else FULL
        self.rdir = out / f"r{k}"
        self.rdir.mkdir(parents=True, exist_ok=True)
        self.state_path = out / "state.json"
        self.state = json.loads(self.state_path.read_text(encoding="utf-8")) if self.state_path.exists() else {}
        self.r = self.state.setdefault(f"r{k}", {})
        self.docs = out if smoke else DOCS  # the smoke writes its reports next to itself
        self.ram_min = None
        threading.Thread(target=self._ram_sampler, daemon=True).start()

    def _ram_sampler(self) -> None:
        while True:
            a = ram_gb()
            self.ram_min = a if self.ram_min is None else min(self.ram_min, a)
            time.sleep(2.0)

    def save(self) -> None:
        tmp = self.state_path.with_name("state.json.tmp")
        tmp.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
        for _try in range(20):  # Windows: a reader (editor, indexer, antivirus) can hold the file for a moment
            try:
                os.replace(tmp, self.state_path)
                return
            except PermissionError:
                time.sleep(0.5)
        os.replace(tmp, self.state_path)  # the 21st try raises if the lock is real

    def log(self, msg: str) -> None:
        line = f"{now()} [r{self.k}] {msg}"
        print(line, flush=True)
        with open(self.out / "lei.log", "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def status(self, step: str, **kw) -> None:
        (self.out / "status.json").write_text(json.dumps({"round": self.k, "step": step, "at": now(), **kw}, indent=1),
                                              encoding="utf-8")  # fmt: skip

    def checks(self, step: str) -> None:
        """The pre-step checks of the STOP rules; stops on the first failure."""
        sha = {f: sha256(ROOT / f) for f in TEST_FILES}
        first = self.state.setdefault("test_sha256", sha)
        changed = [f for f in TEST_FILES if sha[f] != first[f]]
        git_dirty = git("status", "--porcelain", "--", *TEST_FILES)
        free_disk = shutil.disk_usage(ROOT).free / 2**30
        ram = ram_gb()
        arch = subprocess.run([PY, "scripts/check_architecture.py"], cwd=ROOT, capture_output=True, text=True)
        contract = subprocess.run([PY, "scripts/check_contract_sync.py"], cwd=ROOT, capture_output=True, text=True)
        row = {"step": step, "at": now(), "ram_gb": round(ram, 2), "disk_gb": round(free_disk, 1),
               "test_files_unchanged": not changed and not git_dirty, "architecture": arch.returncode == 0,
               "contract": contract.returncode == 0}  # fmt: skip
        self.r.setdefault("checks", []).append(row)
        self.save()
        self.log(f"checks before {step}: {row}")
        if changed or git_dirty:
            self.stop(f"a test-set file changed: {changed or git_dirty}", step)
        if ram < self.cfg["ram_gb"]:
            self.stop(f"RAM available {ram:.2f} GB < {self.cfg['ram_gb']} GB before {step}", step)
        if free_disk < self.cfg["disk_gb"]:
            self.stop(f"disk free {free_disk:.1f} GB < {self.cfg['disk_gb']} GB before {step}", step)
        if arch.returncode != 0:
            self.stop(f"check_architecture.py failed:\n{arch.stdout[-2000:]}{arch.stderr[-2000:]}", step)
        if contract.returncode != 0:
            self.stop(f"check_contract_sync.py failed:\n{contract.stdout[-2000:]}{contract.stderr[-2000:]}", step)
        if not self.smoke and dt.datetime.now() > DEADLINE:
            self.stop(f"deadline: nothing new starts after {DEADLINE:%a %H:%M}", step)

    def stop(self, reason: str, step: str) -> None:
        """STOP rule: write STOPPED_<time>.md, record it in the state, commit, exit 2. No fix is attempted."""
        stamp = time.strftime("%Y%m%d-%H%M")
        path = self.docs / f"STOPPED_{stamp}.md"
        self.state["stopped"] = {"at": now(), "round": self.k, "step": step, "reason": reason, "file": str(path)}
        self.save()
        path.write_text(
            f"# PPO-LEI stopped itself ({now()})\n\n**Round {self.k}, step {step}.** Reason (STOP rules, plan §3):\n\n"
            f"```\n{reason}\n```\n\nNothing was fixed, nothing was deleted. Everything done so far is in "
            f"`{rel(self.out)}` (state.json, lei.log) and the folders it names. The chain waits for a human decision; "
            f"after it, the same command with `--after-stop-ok` continues from the step that stopped.\n\n"
            f"State of round {self.k}:\n\n```json\n{json.dumps(self.r, indent=1)[:6000]}\n```\n",
            encoding="utf-8",
        )  # fmt: skip
        self.log(f"STOPPED: {reason}")
        self.status("STOPPED", reason=reason)
        self.commit(f"PPO-LEI round {self.k} STOPPED at {step}: {reason.splitlines()[0][:120]}")
        sys.exit(2)

    def commit(self, message: str) -> None:
        """Local commit of the chain's small files (zips, checkpoints, tb, worker logs are gitignored). Never pushes."""
        if self.smoke:
            return
        paths = [rel(self.out)] + [rel(Path(p)) for p in self.r.get("folders", [])]
        paths += [rel(p) for p in DOCS.glob("LEI_*.md")] + [rel(p) for p in DOCS.glob("STOPPED_*.md")]
        paths = [p for p in paths if (ROOT / p).exists()]
        add = subprocess.run(["git", "add", "--", *paths], cwd=ROOT, capture_output=True, text=True)
        if not git("diff", "--cached", "--name-only", "--", *paths):
            self.log("commit: nothing to commit")
            return
        res = subprocess.run(["git", "commit", "-m", f"{message}\n\n{TRAILER}", "--", *paths], cwd=ROOT,
                             capture_output=True, text=True)  # fmt: skip
        self.log(f"commit: {res.returncode} {res.stdout.strip()[:300]} {res.stderr.strip()[:300]} {add.stderr[:200]}")

    def tag(self, name: str) -> None:
        """A local tag at the current commit; an existing tag is never moved (D227)."""
        if self.smoke:
            return
        res = subprocess.run(["git", "tag", name], cwd=ROOT, capture_output=True, text=True)
        self.log(f"tag {name}: {'created' if res.returncode == 0 else 'NOT created: ' + res.stderr.strip()}")


def rel(p: Path) -> str:
    return Path(p).resolve().relative_to(ROOT.resolve()).as_posix()


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class _Mem(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]  # fmt: skip


def ram_gb() -> float:
    """Available physical memory (Windows GlobalMemoryStatusEx), GB."""
    st = _Mem()
    st.dwLength = ctypes.sizeof(_Mem)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    return st.ullAvailPhys / 2**30


def kill_tree(pid: int) -> None:
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


def run_watched(cmd: list[str], log_path: Path, timeout_s: float | None, env: dict | None = None, watch=None):
    """Run `cmd` (output appended to log_path); returns (exit code, reason it was killed or None)."""
    with open(log_path, "a", encoding="utf-8") as fh:
        fh.write(f"\n=== {now()} {' '.join(map(str, cmd))}\n")
        fh.flush()
        proc = subprocess.Popen([str(c) for c in cmd], cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT, env=env)
        start = time.monotonic()
        while proc.poll() is None:
            time.sleep(30 if watch else 10)
            reason = watch() if watch else None
            if reason is None and timeout_s is not None and time.monotonic() - start > timeout_s:
                reason = f"timeout after {timeout_s / 60:.0f} min (a hung worker?)"
            if reason:
                kill_tree(proc.pid)
                proc.wait()
                return proc.returncode, reason
        return proc.returncode, None


def new_folder(name: str) -> Path:
    """experiments/<stamp>_<name> (a new name if it exists: nothing is overwritten)."""
    base = ROOT / "experiments" / f"{time.strftime('%Y%m%d-%H%M')}_{name}"
    path, n = base, 1
    while path.exists():
        path, n = base.with_name(f"{base.name}_retry{n}"), n + 1
    return path


# ------------------------------------------------------------------------------------------------------ a) play
def _play_init(model_path: str, scale: float, overrides: dict, map_source: str) -> None:
    spec = importlib.util.spec_from_file_location("lookahead_r1", LOOKAHEAD)
    la = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(la)
    la._init(model_path, scale)  # the R1 lookahead's own worker set-up (CPU, 1 thread, rules)
    _P["la"], _P["scale"], _P["overrides"], _P["map_source"] = la, scale, overrides, map_source
    _P["envs"] = {}  # built on first use, ONE at a time (RAM: two envs per worker left 0.24 GB free, smoke 2026-12-06)


def _env_for(stage: str):
    """The worker's env for `stage`; the other stage's env is dropped first (jobs come calm first, then windy)."""
    import gc

    from src.env.wildfire_env import WildfireEnv

    if stage not in _P["envs"]:
        _P["envs"].clear()
        gc.collect()
        _P["envs"][stage] = WildfireEnv(config_overrides=_P["overrides"][stage], split="train",
                                        map_source=_P["map_source"], record=False)  # fmt: skip
    return _P["envs"][stage]


def _play_episode(job: dict) -> dict:
    """One training fire played by the lookahead; writes <shard>.npz, returns its statistics."""
    from src.contract import GAMMA

    la, env = _P["la"], _env_for(job["stage"])
    t0 = time.perf_counter()
    obs, _ = env.reset(seed=job["seed"])
    steps, chosen, same_det, k, done, info = [], dict.fromkeys(la.CANDIDATES, 0), 0, 0, False, {}
    while not done:
        mask = env.action_masks()
        seed = job["seed"] * 1000 + k  # as in the val lookahead: sim_seed · 1000 + decision
        scored = {n: la._score(env, obs, n, seed, GAMMA) for n in la.CANDIDATES}
        best = max(la.CANDIDATES, key=lambda n: (scored[n][0], -la.CANDIDATES.index(n)))
        action = np.asarray(scored[best][1], dtype=np.int64)
        chosen[best] += 1
        same_det += bool((action == scored["ppo_det"][1]).all())
        grid = np.rint(obs["grid"] * 255.0).astype(np.uint8)
        steps.append((grid, obs["vec"].astype(np.float32).copy(), mask.copy(), action))
        obs, reward, te, tr, info = env.step(action)
        steps[-1] += (float(reward),)
        done, k = te or tr, k + 1
    rewards = [s[4] for s in steps]
    # Cut off at the 6 h limit while still burning (truncated, never terminated, contract §5): the loss does not end
    # there, so the return-to-go gets the tail γ^n·V(last state) from M_{k-1}'s critic, exactly as PPO bootstraps a
    # truncation. Without it the critic would learn "losses stop at 6 h" (smoke 2026-12-06: R1's critic vs the
    # un-bootstrapped returns, MSE 64-136 on the cut-off fires, ~1 on the finished ones).
    tail = la._value(obs) if (tr and not te) else 0.0  # env units (the lookahead's V / reward scale)
    g, rets = tail, []
    for r in reversed(rewards):
        g = r + GAMMA * g
        rets.append(g)
    rets = np.asarray(rets[::-1], dtype=np.float32) * np.float32(_P["scale"])  # critic units
    tmp = Path(job["path"]).with_suffix(".tmp.npz")
    np.savez(tmp, grid=np.stack([s[0] for s in steps]), vec=np.stack([s[1] for s in steps]),
             mask=np.stack([s[2] for s in steps]), action=np.stack([s[3] for s in steps]), ret=rets,
             reward=np.asarray(rewards, dtype=np.float32))  # fmt: skip
    os.replace(tmp, job["path"])
    return {"idx": job["idx"], "stage": job["stage"], "seed": job["seed"], "decisions": len(steps),
            "return": float(sum(rewards)), "burned_ha": float(info.get("burned_ha", 0.0)),
            "fire_out": bool(info.get("fire_out")), "escaped": bool(info.get("escaped")),
            "truncated": bool(tr and not te), "bootstrap_tail_env": round(float(tail), 4),
            "chosen": chosen, "same_as_ppo_det": same_det, "seconds": round(time.perf_counter() - t0, 1)}  # fmt: skip


def step_play(d: Driver, prev: Path) -> None:
    import yaml

    tcfg = yaml.safe_load((RUN / "config.yaml").read_text(encoding="utf-8"))["training"]
    scale = json.loads((RUN / "reward_scale.json").read_text(encoding="utf-8"))["reward_scale"]
    stages = {s["name"]: s["env_overrides"] for s in tcfg["curriculum"]}
    shard_dir = d.out / "checkpoints" / f"r{d.k}_play"
    shard_dir.mkdir(parents=True, exist_ok=True)
    base = 1_000_000 * d.k + (500_000 if d.smoke else 0)  # new seeds per round (and never the smoke's)
    jobs = [{"idx": i, "stage": "calm", "seed": base + i} for i in range(d.cfg["play_calm"])]
    jobs += [{"idx": d.cfg["play_calm"] + i, "stage": "windy", "seed": base + 100_000 + i}
             for i in range(d.cfg["play_windy"])]  # fmt: skip
    for j in jobs:
        j["path"] = str(shard_dir / f"ep_{j['idx']:04d}.npz")
    stats_path = d.rdir / "play_episodes.jsonl"
    done = {json.loads(line)["idx"] for line in stats_path.open(encoding="utf-8")} if stats_path.exists() else set()
    todo = [j for j in jobs if j["idx"] not in done or not Path(j["path"]).exists()]
    d.log(f"a) play: lookahead with {prev.name} on {len(jobs)} training fires ({len(done)} done before), "
          f"{d.cfg['play_workers']} CPU workers")  # fmt: skip
    t0, n0 = time.time(), len(jobs) - len(todo)
    while todo:
        try:
            with ProcessPoolExecutor(d.cfg["play_workers"], initializer=_play_init,
                                     initargs=(str(prev), scale, {s: stages[s] for s in ("calm", "windy")},
                                               tcfg["env"]["map_source"])) as pool:  # fmt: skip
                futures = {pool.submit(_play_episode, j): j for j in todo}
                pending = set(futures)
                while pending:
                    finished, pending = wait(pending, timeout=60, return_when=FIRST_COMPLETED)
                    for f in finished:
                        row = f.result()
                        with open(stats_path, "a", encoding="utf-8") as fh:
                            fh.write(json.dumps(row) + "\n")
                        done.add(row["idx"])
                    n = len(done)
                    rate = (n - n0) / max(time.time() - t0, 1)
                    d.status("a) play", fires_done=n, fires=len(jobs), eta_min=round((len(jobs) - n) / rate / 60, 1)
                             if rate else None, ram_min_gb=round(d.ram_min or 0, 2))  # fmt: skip
                    if finished:
                        d.log(f"   play {n}/{len(jobs)} ({(time.time() - t0) / 60:.1f} min)")
            todo = []
        except BrokenProcessPool as err:
            d.r["play_worker_crashes"] = d.r.get("play_worker_crashes", 0) + 1
            d.save()
            d.log(f"play: a worker crashed ({err!r}), crash {d.r['play_worker_crashes']}")
            if d.r["play_worker_crashes"] >= 2:
                d.stop(f"lookahead worker crashed twice (last: {err!r})", "a) play")
            todo = [j for j in jobs if j["idx"] not in done]
    rows = [json.loads(line) for line in stats_path.open(encoding="utf-8")]
    rows = list({r["idx"]: r for r in rows}.values())
    n_dec = sum(r["decisions"] for r in rows)
    summary = {"fires": len(rows), "decisions": n_dec, "minutes": round((time.time() - t0) / 60, 1),
               "mean_return": {s: float(np.mean([r["return"] for r in rows if r["stage"] == s])) for s in ("calm", "windy")},
               "chosen_share": {c: round(sum(r["chosen"][c] for r in rows) / n_dec, 4) for c in rows[0]["chosen"]},
               "same_as_ppo_det_share": round(sum(r["same_as_ppo_det"] for r in rows) / n_dec, 4),
               "fire_out_share": round(float(np.mean([r["fire_out"] for r in rows])), 3),
               "escaped_share": round(float(np.mean([r["escaped"] for r in rows])), 3),
               "truncated_share": round(float(np.mean([r.get("truncated", False) for r in rows])), 3),
               "ram_min_gb": round(d.ram_min or 0, 2)}  # fmt: skip
    (d.rdir / "play_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    d.r["play"] = summary
    d.save()
    d.log(f"a) play done: {json.dumps(summary)}")


# --------------------------------------------------------------------------------------------------- b) distill
def distill_child(args_path: Path) -> None:
    """Separate process (its own device): fit a copy of M_{k-1} to the lookahead's choices → distilled.zip."""
    import torch

    from src.agents._bc_kl import _BCAnchoredPPO
    from src.agents.bc import _obs

    a = json.loads(args_path.read_text(encoding="utf-8"))
    dev = "cuda" if torch.cuda.is_available() and a["device"] == "cuda" else "cpu"
    shards = sorted(Path(a["shards"]).glob("ep_*.npz"))
    held_pos = {i for i in range(len(shards)) if i % a["held_every"] == a["held_every"] - 1} or {len(shards) - 1}
    parts = {"train": [], "held": []}
    for i, p in enumerate(shards):
        with np.load(p) as z:
            parts["held" if i in held_pos else "train"].append({k: z[k] for k in ("grid", "vec", "mask", "action", "ret")})
    data = {s: {k: np.concatenate([e[k] for e in eps]) for k in eps[0]} for s, eps in parts.items()}
    train, held = data["train"], data["held"]
    model = _BCAnchoredPPO.load(a["prev"], device=dev)
    policy = model.policy
    prev = copy.deepcopy(policy)
    prev.set_training_mode(False)
    for p in prev.parameters():
        p.requires_grad_(False)
    opt = torch.optim.Adam(policy.parameters(), lr=a["lr"])
    rng = np.random.default_rng(a["seed"])
    bs = a["batch"]

    def losses(batch: dict, idx) -> dict:
        obs = _obs(batch, idx, dev)
        acts = torch.as_tensor(batch["action"][idx], device=dev)
        dist = policy.get_distribution(obs, action_masks=batch["mask"][idx])
        with torch.no_grad():
            ref = prev.get_distribution(obs, action_masks=batch["mask"][idx])
        kl = torch.stack([torch.distributions.kl_divergence(p, q) for p, q in
                          zip(dist.distributions, ref.distributions, strict=True)], 1).sum(1).mean()  # fmt: skip
        ce = -dist.log_prob(acts).mean()
        v = torch.nn.functional.mse_loss(policy.predict_values(obs).flatten(), torch.as_tensor(batch["ret"][idx], device=dev))
        with torch.no_grad():
            same = dist.get_actions(deterministic=True) == acts
        return {"ce": ce, "kl": kl, "value": v, "agree": same.all(1).float().mean(), "agree_dim": same.float().mean()}

    def evaluate() -> dict:
        policy.set_training_mode(False)
        sums, n = {}, len(held["ret"])
        with torch.no_grad():
            for s in range(0, n, bs):
                idx = slice(s, min(s + bs, n))
                for key, val in losses(held, idx).items():
                    sums[key] = sums.get(key, 0.0) + float(val) * (idx.stop - idx.start)
        return {f"held_{k}": v / n for k, v in sums.items()}

    history = [{"epoch": 0, **evaluate()}]  # epoch 0 = M_{k-1} itself vs the lookahead
    best, best_state = history[0]["held_ce"], {k: v.detach().clone() for k, v in policy.state_dict().items()}
    history[0]["best"] = True
    n = len(train["ret"])
    for epoch in range(1, a["epochs"] + 1):
        policy.set_training_mode(True)
        sums = {}
        order = rng.permutation(n)
        for s in range(0, n, bs):
            idx = order[s : s + bs]
            out = losses(train, idx)
            loss = out["ce"] + a["kl"] * out["kl"] + a["vcoef"] * out["value"]
            if not torch.isfinite(loss):
                print(f"NONFINITE loss in distill epoch {epoch}: {({k: float(v) for k, v in out.items()})}", flush=True)
                sys.exit(3)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(policy.parameters(), model.max_grad_norm)
            opt.step()
            for key, val in out.items():
                sums[key] = sums.get(key, 0.0) + float(val) * len(idx)
        row = {"epoch": epoch, **{f"train_{k}": v / n for k, v in sums.items()}, **evaluate()}
        if row["held_ce"] < best:
            best, best_state = row["held_ce"], {k: v.detach().clone() for k, v in policy.state_dict().items()}
            for h in history:
                h.pop("best", None)
            row["best"] = True
        history.append(row)
        print(json.dumps(row), flush=True)
    policy.load_state_dict(best_state)
    out = Path(a["out"])
    tmp = out.with_name("distilled.tmp.zip")
    model.save(tmp)
    os.replace(tmp, out)
    (out.parent / "distill_history.json").write_text(json.dumps(
        {"device": dev, "train_samples": n, "held_samples": len(held["ret"]), "episodes": len(shards),
         "held_episodes": len(held_pos), "settings": a, "history": history}, indent=1), encoding="utf-8")  # fmt: skip
    print(f"DISTILLED {out} on {dev}, best epoch {next(h['epoch'] for h in history if h.get('best'))}", flush=True)


def step_distill(d: Driver, prev: Path) -> None:
    out = d.out / "checkpoints" / f"r{d.k}_distilled.zip"
    a = {"prev": str(prev), "shards": str(d.out / "checkpoints" / f"r{d.k}_play"), "out": str(out),
         "epochs": d.cfg["distill_epochs"], "lr": d.cfg["distill_lr"], "batch": d.cfg["distill_batch"],
         "kl": d.cfg["distill_kl"], "vcoef": d.cfg["distill_vcoef"], "held_every": d.cfg["held_every"],
         "seed": d.k}  # fmt: skip
    for device in (d.cfg["learner"], "cpu") if d.cfg["learner"] == "cuda" else ("cpu",):
        a["device"] = device
        args_path = d.rdir / "distill_args.json"
        args_path.write_text(json.dumps(a, indent=1), encoding="utf-8")
        env = dict(os.environ)
        if device == "cpu":
            env["CUDA_VISIBLE_DEVICES"] = "-1"
        d.log(f"b) distill on {device}: {json.dumps(a)}")
        d.status("b) distill", device=device)
        code, why = run_watched([PY, Path(__file__), "--distill-child", args_path], d.rdir / "distill.log", 3 * 3600, env)
        d.r.setdefault("distill_attempts", []).append({"device": device, "exit": code, "killed": why, "at": now()})
        d.save()
        if code == 3:
            d.stop("NaN/inf loss in the distillation (distill.log)", "b) distill")
        if code == 0 and out.exists():
            break
        d.log(f"distill on {device} failed (exit {code}, {why})")
    else:
        d.stop(f"distillation failed on every device: {d.r['distill_attempts']}", "b) distill")
    shutil.copy(out.parent / "distill_history.json", d.rdir / "distill_history.json")
    hist = json.loads((d.rdir / "distill_history.json").read_text(encoding="utf-8"))
    best = next(h for h in hist["history"] if h.get("best"))
    d.r["distill"] = {"model": rel(out), "sha256": sha256(out), "device": hist["device"],
                      "train_samples": hist["train_samples"], "held_samples": hist["held_samples"],
                      "epoch0": hist["history"][0], "best": best}  # fmt: skip
    d.save()
    d.log(f"b) distill done: best epoch {best['epoch']}, held-out CE {hist['history'][0]['held_ce']:.3f} → "
          f"{best['held_ce']:.3f}, agreement per order {hist['history'][0]['held_agree_dim']:.3f} → {best['held_agree_dim']:.3f}")  # fmt: skip


# ------------------------------------------------------------------------------------------------------- c) PPO
def _ppo_watch(run_dir: Path, explode: float):
    """STOP-rule watcher during PPO: health flag, NaN/inf, exploding loss. Returns a reason or None.

    A health.json already there when the watcher starts was a STOP the humans already decided on (team 2026-12-06,
    round 1: finish the PPO after the flat_eval_return flag); the file is kept as it is and only a NEW flag (the
    resumed training rewrites the file) stops the chain."""
    health = run_dir / "health.json"
    seen = health.read_text(encoding="utf-8") if health.exists() else None

    def check() -> str | None:
        if health.exists() and health.read_text(encoding="utf-8") != seen:
            return f"health flag: {(run_dir / 'health.json').read_text(encoding='utf-8')[:1500]}"
        log = run_dir / "logs" / "train.jsonl"
        if not log.exists():
            return None
        rows = [json.loads(x) for x in log.open(encoding="utf-8") if '"ppo_update"' in x]
        for r in rows:
            bad = [k for k, v in r.items() if k.startswith("train_") and isinstance(v, float) and not np.isfinite(v)]
            if bad:
                return f"NaN/inf in {bad} at {r.get('step')} decisions"
        if len(rows) > 5:
            for key in ("train_loss", "train_value_loss"):
                ref = float(np.median([abs(r[key]) for r in rows[:5]]))
                worst = max(rows[5:], key=lambda r: abs(r[key]))
                if ref > 0 and abs(worst[key]) > explode * ref:
                    return f"exploding {key}: {worst[key]:.4g} at {worst.get('step')} decisions > {explode:g} × {ref:.4g}"
        return None

    return check


def step_ppo(d: Driver, start: Path) -> Path:
    from src.agents._finetune import _prepare

    name = f"lei{'_smoke' if d.smoke else ''}_r{d.k}_ppo"
    if "ppo_dir" not in d.r:  # a crash between _prepare and save: adopt the folder made for the same start model
        want = sha256(start)
        for old in sorted((ROOT / "experiments").glob(f"*_{name}")):
            ft = old / "finetune.json"
            if ft.exists() and json.loads(ft.read_text(encoding="utf-8")).get("start_sha256") == want:
                d.r["ppo_dir"] = str(old)
                d.r.setdefault("folders", []).append(str(old))
                d.save()
                d.log(f"c) PPO: adopting {rel(old)} (prepared for this start model before a crash)")
                break
    if "ppo_dir" not in d.r:
        over ={"max_hours": d.cfg["ppo_hours"], "decisions": 100_000_000, "learner_device": d.cfg["learner"],
                "seed": 1 + d.k, "checkpoint_minutes": d.cfg["ppo_ckpt_min"],
                "evaluation": {"every_decisions": d.cfg["ppo_eval_every"], **({"scenarios": 2} if d.smoke else {})}}  # fmt: skip
        run_dir = _prepare("R1", False, str(start), "start", name, over)
        d.r["ppo_dir"] = str(run_dir)
        d.r.setdefault("folders", []).append(str(run_dir))
        d.save()
    run_dir = Path(d.r["ppo_dir"])
    d.log(f"c) PPO: {rel(run_dir)} (variant R1: β 0.1, lr 1e-4, ent 0.002; start + anchor {start.name}; "
          f"{d.cfg['ppo_hours']} h; learner {d.cfg['learner']} with CPU fallback)")  # fmt: skip
    d.status("c) PPO", run=rel(run_dir))
    code, why = run_watched([PY, "scripts/train_commander.py", "--finetune-resume", run_dir], d.rdir / "ppo_console.log",
                            None, None, _ppo_watch(run_dir, d.cfg["explode"]))  # fmt: skip
    if why:
        d.stop(f"during PPO: {why}", "c) PPO")
    done = run_dir / "done.json"
    if code != 0 or not done.exists():
        restarts = (run_dir / "restarts.json").read_text(encoding="utf-8") if (run_dir / "restarts.json").exists() else ""
        d.stop(f"the fine-tune supervisor gave up (exit {code}); restarts.json:\n{restarts[-3000:]}", "c) PPO")
    info = json.loads(done.read_text(encoding="utf-8"))
    attempts = json.loads((run_dir / "restarts.json").read_text(encoding="utf-8"))["attempts"]
    d.r["ppo"] = {"run": rel(run_dir), "model_sha256": sha256(run_dir / "model.zip"), **info,
                  "attempts": [{k: a.get(k) for k in ("attempt", "device", "outcome", "exit_hex")} for a in attempts]}  # fmt: skip
    d.save()
    d.log(f"c) PPO done: {json.dumps(d.r['ppo'])}")
    return run_dir / "model.zip"


# ----------------------------------------------------------------------------------------------------- d) score
def step_score(d: Driver, distilled: Path, model: Path) -> None:
    k, lim = d.k, d.cfg["val_limit"]
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="-1")  # scoring workers on the CPU
    for what in ("validate", "lookahead"):
        key = f"{what}_dir"
        while key not in d.r or not (Path(d.r[key]) / ("summary.json")).exists():
            folder = new_folder(f"lei{'_smoke' if d.smoke else ''}_r{k}_{'val_v2' if what == 'validate' else 'lookahead_val_v2'}")
            if what == "validate":
                cmd = [PY, "scripts/validate_training.py", "--set", "val_v2", "--workers", d.cfg["val_workers"],
                       "--out", folder, "--policies", f"D{k}=ppo:{rel(distilled)}", f"M{k}=ppo:{rel(model)}",
                       f"R1=ppo:{rel(R1_MODEL)}"]  # fmt: skip
            else:
                cmd = [PY, LOOKAHEAD, "--out", folder, "--workers", d.cfg["val_workers"], "--model", rel(model)]
            cmd += ["--limit", lim] if lim else []
            d.r[key] = str(folder)
            d.r.setdefault("folders", []).append(str(folder))
            d.save()
            d.log(f"d) score: {what} → {rel(folder)}")
            d.status(f"d) score: {what}", folder=rel(folder))
            code, why = run_watched(cmd, d.rdir / f"{what}.log", d.cfg[f"timeout_{what}_min"] * 60, env)
            if code != 0 or why or not (folder / "summary.json").exists():
                d.r[f"{what}_failures"] = d.r.get(f"{what}_failures", 0) + 1
                d.save()
                d.log(f"{what} failed (exit {code}, {why})")
                if d.r[f"{what}_failures"] >= 2:
                    d.stop(f"{what} scoring failed twice (exit {code}, {why}); see {rel(d.rdir)}/{what}.log", "d) score")
                del d.r[key]


def _rows(path: Path, policy: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return {r["scenario"]: r for r in csv.DictReader(fh) if r["policy"] == policy}


def ci(diff: np.ndarray) -> dict:
    from scipy import stats

    n, m = len(diff), float(diff.mean())
    half = float(stats.t.ppf(0.975, n - 1) * diff.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
    return {"n": n, "mean": round(m, 4), "lo": round(m - half, 4), "hi": round(m + half, 4),
            "better": int((diff > 1e-9).sum()), "worse": int((diff < -1e-9).sum())}  # fmt: skip


def step_gate(d: Driver) -> dict:
    k = d.k
    vdir, ldir = Path(d.r["validate_dir"]), Path(d.r["lookahead_dir"])
    own = {f"D{k}": _rows(vdir / "episodes.csv", f"D{k}"), f"M{k}": _rows(vdir / "episodes.csv", f"M{k}"),
           "R1 (re-scored)": _rows(vdir / "episodes.csv", "R1"), f"LA(M{k})": _rows(ldir / "episodes.csv", "lookahead")}  # fmt: skip
    ref = {name: _rows(ROOT / p, pol) for name, (p, pol) in REF.items()}
    fires = list(own[f"M{k}"])
    ret = lambda rows: np.array([float(rows[f]["episode_return"]) for f in fires])  # noqa: E731
    drift = float(np.abs(ret(own["R1 (re-scored)"]) - ret(ref["R1"])).max())
    means = {n: round(float(ret(r).mean()), 4) for n, r in {**own, **ref}.items()}
    bands = {f: own[f"M{k}"][f]["stage_bin"] for f in fires}
    pairs = {}
    for a in (f"M{k}", f"D{k}", f"LA(M{k})"):
        for b in ("nearest", "line_ahead", "R1", "LA(R1)", "do_nothing"):
            diff = ret(own[a]) - ret(ref[b])
            row = {"all": ci(diff)}
            for band in ("calm", "windy", "full"):
                sel = np.array([bands[f] == band for f in fires])
                if sel.sum() > 1:
                    row[band] = ci(diff[sel])
            pairs[f"{a} − {b}"] = row
    d_pol = means[f"M{k}"] - means["R1"]
    d_la = means[f"LA(M{k})"] - means["LA(R1)"]
    passed = d_pol >= d.cfg["gate_policy"] or d_la >= d.cfg["gate_lookahead"]
    gate = {"round": k, "fires": len(fires), "means": means, "policy_minus_R1": round(d_pol, 4),
            "lookahead_minus_LA_R1": round(d_la, 4), "rule": f"pass if M{k} − R1 ≥ +{d.cfg['gate_policy']} OR "
            f"LA(M{k}) − LA(R1) ≥ +{d.cfg['gate_lookahead']} (means)", "passed": passed,
            "decision": (f"continue: round {k + 1} may start (after the human 'go')" if k == 1 else
                         "best round = the passed round with the higher LA mean") if passed else
            (f"stop: round {k} failed the gate" + ("; round 2 is skipped (plan §3)" if k == 1 else "")),
            "R1_reproduction_max_abs_diff": drift}  # fmt: skip
    d.r["gate"], d.r["pairs"] = gate, pairs
    d.save()
    (d.rdir / "analysis.json").write_text(json.dumps({"gate": gate, "pairs": pairs}, indent=1), encoding="utf-8")
    d.log(f"gate: {json.dumps(gate)}")
    if drift > 1e-6:
        d.stop(f"R1 does not reproduce its earlier val-v2 returns (max |diff| {drift:.3g}): code or simulator changed",
               "d) score")  # fmt: skip
    return gate


# --------------------------------------------------------------------------------------------------- reports
def fmt_ci(c: dict) -> str:
    return f"{c['mean']:+.3f} ({c['lo']:+.3f} … {c['hi']:+.3f})"


def write_reports(d: Driver, gate: dict, stop_reason: str | None) -> None:
    k, r = d.k, d.r
    p, dist, ppo = r["play"], r["distill"], r["ppo"]
    e0, best = dist["epoch0"], dist["best"]
    lines = [f"# PPO-LEI round {k} ({now()[:10]}){' (SMOKE: tiny sizes, numbers mean nothing)' if d.smoke else ''}",
             "", f"**Plan:** `PLAN_FINAL_PUSH_2026-12-06.md` §1 (D239). **Start model** M{k - 1} = `{r['prev']}`. "
             f"Settings fixed: β 0.1 · lr 1e-4 · ent 0.002; reward, env, spaces frozen (contract v3). Val-v2 only, "
             f"never a test set. Driver: `{rel(d.out)}/lei.py`, state `state.json`, log `lei.log`.", "",
             "## Verdict (gate)", "",
             f"| | val-v2 mean ({gate['fires']} fires) |", "|---|---|"]  # fmt: skip
    for name in (f"LA(M{k})", "LA(R1)", "nearest", "line_ahead", "R1", f"M{k}", f"D{k}", "do_nothing"):
        lines.append(f"| {name} | {gate['means'][name]:+.3f} |")
    lines += ["", f"- M{k} − R1 = **{gate['policy_minus_R1']:+.3f}** (gate ≥ +{d.cfg['gate_policy']})",
              f"- LA(M{k}) − LA(R1) = **{gate['lookahead_minus_LA_R1']:+.3f}** (gate ≥ +{d.cfg['gate_lookahead']})",
              f"- **{'PASSED' if gate['passed'] else 'FAILED'}** → {gate['decision']}",
              f"- R1 re-scored in the same run: max |difference| to its earlier val-v2 returns "
              f"{gate['R1_reproduction_max_abs_diff']:.2g} (0 = same code and simulator)"]  # fmt: skip
    if stop_reason:
        lines.append(f"- **STOP rule:** {stop_reason}")
    lines += ["", "## Paired differences (95 % t-intervals over the fires; positive = the first is better)", "",
              "| pair | all | calm | windy | full | better / worse |", "|---|---|---|---|---|---|"]  # fmt: skip
    for name, row in r["pairs"].items():
        lines.append(f"| {name} | {fmt_ci(row['all'])} | " + " | ".join(
            f"{row[b]['mean']:+.3f}" if b in row else "" for b in ("calm", "windy", "full"))
            + f" | {row['all']['better']} / {row['all']['worse']} |")  # fmt: skip
    lines += ["", "## a) Play: the lookahead on training fires", "",
              f"{p['fires']} fires (calm + windy, train tiles, seeds new for this round), {p['decisions']:,} decisions, "
              f"{p['minutes']} min on {d.cfg['play_workers']} CPU workers. Mean return calm {p['mean_return']['calm']:+.3f}, "
              f"windy {p['mean_return']['windy']:+.3f}; fire out {p['fire_out_share']:.0%}, escaped {p['escaped_share']:.0%}, "
              f"cut off at 6 h {p.get('truncated_share', 0):.0%} (return-to-go bootstrapped with M{k - 1}'s critic there). "
              f"Chosen: " + ", ".join(f"{c} {s:.1%}" for c, s in p["chosen_share"].items())
              + f"; the chosen order equals M{k - 1}'s deterministic order in {p['same_as_ppo_det_share']:.1%} of "
              f"decisions (what the distillation can change). Lowest RAM available while playing: {p['ram_min_gb']} GB.",
              "", "## b) Distill", "",
              f"{dist['train_samples']:,} training + {dist['held_samples']:,} held-out decisions (every "
              f"{d.cfg['held_every']}th episode held out), device {dist['device']}, ≤ {d.cfg['distill_epochs']} epochs, "
              f"lr {d.cfg['distill_lr']}, batch {d.cfg['distill_batch']}, KL weight {d.cfg['distill_kl']}, value weight "
              f"{d.cfg['distill_vcoef']}.", "",
              "| held-out | M%d (epoch 0) | D%d (best epoch %d) |" % (k - 1, k, best["epoch"]), "|---|---|---|",
              f"| −log π(lookahead's order) | {e0['held_ce']:.3f} | {best['held_ce']:.3f} |",
              f"| per-order agreement | {e0['held_agree_dim']:.3f} | {best['held_agree_dim']:.3f} |",
              f"| whole-order agreement | {e0['held_agree']:.3f} | {best['held_agree']:.3f} |",
              f"| KL to M{k - 1} | {e0['held_kl']:.4f} | {best['held_kl']:.4f} |",
              f"| critic MSE vs return-to-go | {e0['held_value']:.4f} | {best['held_value']:.4f} |",
              "", f"Model `{dist['model']}` (gitignored), sha256 `{dist['sha256'][:16]}…`.",
              "", "## c) PPO", "",
              f"`{ppo['run']}`: {ppo['decisions']:,} decisions, {ppo['active_h']} active h, stopped by {ppo['stopped_by']}, "
              f"learner {ppo['learner_device']}, masked actions taken {ppo['masked_actions_taken']}. Attempts: "
              + "; ".join(f"{a['attempt']} {a['device']} {a['outcome']}" for a in ppo["attempts"])
              + f". Model sha256 `{ppo['model_sha256'][:16]}…`.",
              "", "## d) Files", "",
              f"- val-v2 policies: `{rel(Path(r['validate_dir']))}` · lookahead: `{rel(Path(r['lookahead_dir']))}`",
              f"- round folder: `{rel(d.rdir)}` (play_summary.json, play_episodes.jsonl, distill_history.json, "
              f"analysis.json, logs)", "",
              "## Checks before each step", "", "| step | RAM GB | disk GB | test files | architecture | contract |",
              "|---|---|---|---|---|---|"]  # fmt: skip
    for c in r.get("checks", []):
        lines.append(f"| {c['step']} | {c['ram_gb']} | {c['disk_gb']} | {'unchanged' if c['test_files_unchanged'] else 'CHANGED'}"
                     f" | {'ok' if c['architecture'] else 'FAIL'} | {'ok' if c['contract'] else 'FAIL'} |")  # fmt: skip
    (d.docs / f"LEI_ROUND_{k}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    gates = d.docs / "LEI_GATES.md"
    head = "" if gates.exists() else ("# PPO-LEI gate decisions (D239)\n\nEvery continue / stop decision of the chain, "
                                      "with the numbers that decided it (rules: `PLAN_FINAL_PUSH_2026-12-06.md` §3).\n")  # fmt: skip
    entry = (f"\n## {now()}: round {k} {'PASSED' if gate['passed'] else 'FAILED'}{' (smoke)' if d.smoke else ''}\n\n"
             f"- rule: {gate['rule']}\n- M{k} {gate['means'][f'M{k}']:+.3f} vs R1 {gate['means']['R1']:+.3f}: "
             f"**{gate['policy_minus_R1']:+.3f}**\n- LA(M{k}) {gate['means'][f'LA(M{k})']:+.3f} vs LA(R1) "
             f"{gate['means']['LA(R1)']:+.3f}: **{gate['lookahead_minus_LA_R1']:+.3f}**\n- STOP-rule floors: "
             f"M{k} ≥ R1 − {d.cfg['stop_drop']} and LA(M{k}) ≥ LA(R1) − {d.cfg['stop_drop']}: "
             f"{'BROKEN: ' + stop_reason if stop_reason else 'held'}\n- decision: {gate['decision']}\n"
             f"- report: `LEI_ROUND_{k}.md`\n")  # fmt: skip
    with open(gates, "a", encoding="utf-8") as fh:
        fh.write(head + entry)


# ------------------------------------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--round", type=int, choices=[1, 2])
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--after-stop-ok", action="store_true", help="a human decided after a STOP: continue")
    ap.add_argument("--distill-child", type=Path, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.distill_child:
        return distill_child(args.distill_child)
    out = (args.out if args.out.is_absolute() else ROOT / args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if out != HERE and not (out / "lei.py").exists():
        shutil.copy(Path(__file__), out / "lei.py")  # the smoke folder keeps the code it ran
    d = Driver(out, args.round, args.smoke)
    if d.state.get("stopped") and not args.after_stop_ok:
        sys.exit(f"the chain STOPPED ({d.state['stopped']}); a human decides, then add --after-stop-ok")
    if d.state.pop("stopped", None):  # a human decided: the stopped step gets its two tries again
        for rk in [k for k in d.state if k.startswith("r")]:
            for c in [c for c in d.state[rk] if c.endswith("_failures") or c == "play_worker_crashes"]:
                d.state[rk].setdefault("counters_reset_after_stop", []).append({c: d.state[rk].pop(c), "at": now()})
    # The loader checks every model against the model_meta.json of its run folder (D223): the distilled models
    # (<out>/checkpoints/*.zip) have the source run's network, spaces and contract, so their metadata is the source
    # run's, copied as every fine-tune run copies it.
    if not (out / "model_meta.json").exists():
        shutil.copy(RUN / "model_meta.json", out / "model_meta.json")
    if args.round == 2:
        r1 = d.state.get("r1", {})
        if not r1.get("gate", {}).get("passed"):
            sys.exit("round 2 runs only after round 1 passed its gate (plan §3); round 1: " + json.dumps(r1.get("gate")))
        prev = ROOT / r1["ppo"]["run"] / "model.zip"
    else:
        prev = R1_MODEL
    d.r.update(prev=rel(prev), prev_sha256=sha256(prev), settings=d.cfg, smoke=args.smoke)
    d.r.setdefault("started", now())
    d.r.setdefault("folders", [])
    d.save()
    d.log(f"=== round {args.round}{' SMOKE' if args.smoke else ''} from {rel(prev)} (commit {git('rev-parse', '--short', 'HEAD')})")
    if "play" not in d.r:
        d.checks("a) play")
        step_play(d, prev)
    distilled = d.out / "checkpoints" / f"r{d.k}_distilled.zip"
    if "distill" not in d.r:
        d.checks("b) distill")
        step_distill(d, prev)
    if "ppo" not in d.r:
        d.checks("c) PPO")
        model = step_ppo(d, distilled)
    else:
        model = ROOT / d.r["ppo"]["run"] / "model.zip"
    if "gate" not in d.r:
        d.checks("d) score")
        step_score(d, distilled, model)
        gate = step_gate(d)
    else:
        gate = d.r["gate"]
    means = gate["means"]
    drop = [f"M{d.k} {means[f'M{d.k}']:+.3f} < R1 − {d.cfg['stop_drop']} ({means['R1'] - d.cfg['stop_drop']:+.3f})"] if (
        means[f"M{d.k}"] < means["R1"] - d.cfg["stop_drop"]) else []  # fmt: skip
    if means[f"LA(M{d.k})"] < means["LA(R1)"] - d.cfg["stop_drop"]:
        drop.append(f"LA(M{d.k}) {means[f'LA(M{d.k})']:+.3f} < LA(R1) − {d.cfg['stop_drop']} "
                    f"({means['LA(R1)'] - d.cfg['stop_drop']:+.3f})")  # fmt: skip
    write_reports(d, gate, "; ".join(drop) or None)
    d.r["finished"] = now()
    d.save()
    if drop:
        d.stop("score dropped more than 0.15 below the start: " + "; ".join(drop), "gate")
    d.status("round done: waiting for the human 'go'", gate=gate)
    d.commit(f"PPO-LEI round {d.k}: {'PASSED' if gate['passed'] else 'FAILED'} the gate (M{d.k} − R1 "
             f"{gate['policy_minus_R1']:+.3f}, LA(M{d.k}) − LA(R1) {gate['lookahead_minus_LA_R1']:+.3f}); "
             f"LEI_ROUND_{d.k}.md, LEI_GATES.md")  # fmt: skip
    d.tag(f"lei-round{d.k}")
    d.log(f"=== round {d.k} done; waiting for the human 'go'")


if __name__ == "__main__":
    main()

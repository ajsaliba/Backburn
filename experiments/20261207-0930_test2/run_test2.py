"""Second test use (2026-12-07): runs the six stages of docs/audit/fine_tuning/TEST2_RULES_2026-12-07.md once, in
order, each into its own new folder. Before and after every stage the sha256 of both test-set files is checked; a
change stops the driver. Log: driver.log next to this file.

    uv run python experiments/20261207-0930_test2/run_test2.py
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXP = ROOT / "experiments"
TEST_FILES = {
    "configs/test_set.yaml": "20a256ce85f57115dfa158099cb76834cd9cd858e9f69fd75cd4ee8960657879",
    "configs/test_v2_set.yaml": "06396697e1cf141ccac2fe814c9d0ceab1338263817abe6440e5050891a92a37",
}
R1 = "experiments/20261205-1818_finetune_R1/model.zip"
U1B = "experiments/20261206-2145_unitnet_U1b_imitation/model.zip"
BBEST = "experiments/20261207-0333_longrun_B_ppo/checkpoints/ft_84480.zip"
PPO = "experiments/20261125-1532_commander/checkpoints/full_3366240_steps.zip"
MDP = "experiments/20261124-1310_abstract_mdp"
BASE = ["do_nothing", "nearest", "line_ahead", f"mdp_q=mdp:{MDP}/mdp_q.json", f"mdp_vi=mdp:{MDP}/mdp_vi.json"]
# One PPO model per stage: a saved model.zip / checkpoint carries its rollout buffer (1.23 GiB per loaded copy); the
# first attempt loaded four per worker and ran out of memory
# (experiments/20261207-0930_test2_testv2_policies/ABANDONED.txt). Single-model folders, as on Dec 5 and on val.
PPO_STAGES = [("ppo", f"ppo_full_3366240=ppo:{PPO}", "6"), ("R1", f"R1=ppo:{R1}", "6"), ("U1b", f"U1b=ppo:{U1B}", "6"),
              ("Bbest", f"Bbest=ppo:{BBEST}", "3")]  # fmt: skip


def _log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(HERE / "driver.log", "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def _check_tests() -> None:
    for rel, want in TEST_FILES.items():
        got = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        if got != want:
            _log(f"STOP: {rel} changed ({got})")
            sys.exit(2)


def _stages() -> list[tuple[str, list[str]]]:
    py = [sys.executable]
    out = []
    for s in ("test_v2", "test"):
        tag = s.replace("_", "")
        vt = [*py, "scripts/validate_training.py", "--set", s, "--final"]
        out.append((f"20261207-0930_test2_{tag}_base", [*vt, "--workers", "8", "--policies", *BASE]))
        for label, spec, workers in PPO_STAGES:
            if (tag, label) == ("test", "U1b"):  # first try hung (a pool worker died): rerun, new folder, 3 workers
                label, workers = "U1b_rerun1", "3"
            out.append((f"20261207-0930_test2_{tag}_{label}", [*vt, "--workers", workers, "--policies", spec]))
        la = [*py, str(HERE / "lookahead_test.py"), "--set", s, "--final"]
        out.append((f"20261207-0930_test2_{tag}_L1", [*la, "--workers", "8"]))
        # LA(U1b) dropped (team 2026-12-07, before any hard-test result, for a shorter run); the test-v2 run hung at
        # 57/60 (20261207-0930_test2_testv2_LA_U1b/ABANDONED.txt) and is rerun by hand after this driver into
        # 20261207-0930_test2_testv2_LA_U1b_rerun1 (team 2026-12-07). L1 is the final commander.
    la = [*py, str(HERE / "lookahead_test.py"), "--set", "test_v2", "--final"]
    # rerun1 stopped by hand (the user left, 2026-12-07 ~11:45, ABANDONED.txt): rerun2 is the next try
    # rerun2 lost to a laptop bluescreen at 35/60 (0x4E, 12:10, ABANDONED.txt): rerun3 with 4 workers (user 2026-12-07)
    out.append(("20261207-0930_test2_testv2_LA_U1b_rerun3", [*la, "--workers", "4", "--actor", U1B]))
    return out


def _stay_awake() -> None:
    """Ask Windows not to sleep while this process runs (standby froze long run B); released when it exits."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED


def main() -> None:
    _stay_awake()
    _log("start")
    for name, cmd in _stages():
        folder = EXP / name
        if (folder / "summary.json").exists():
            _log(f"skip {name}: done")
            continue
        if folder.exists():
            _log(f"STOP: {name} exists without summary.json (crash?): rerun by hand into a new folder")
            sys.exit(3)
        _check_tests()
        _log(f"run {name}")
        t0 = time.time()
        log = HERE / f"{name}.log"
        with open(log, "w", encoding="utf-8") as fh:
            proc = subprocess.Popen([*cmd, "--out", f"experiments/{name}"], cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT)
            warned = False
            while (rc := proc.poll()) is None:  # a dead pool worker hangs the pool silently: say so, never kill
                time.sleep(30)
                if not warned and time.time() - log.stat().st_mtime > 600:
                    _log(f"STALL {name}: no progress for 10 min (pool worker died?)")
                    warned = True
        _log(f"done {name} rc={rc} {time.time() - t0:.0f} s")
        if rc != 0:
            _log(f"STOP: {name} failed")
            sys.exit(rc)
        _check_tests()
    _log("all stages done")


if __name__ == "__main__":
    main()

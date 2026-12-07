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
POLICIES = ["do_nothing", "nearest", "line_ahead", f"mdp_q=mdp:{MDP}/mdp_q.json", f"mdp_vi=mdp:{MDP}/mdp_vi.json",
            f"ppo_full_3366240=ppo:{PPO}", f"R1=ppo:{R1}", f"U1b=ppo:{U1B}", f"Bbest=ppo:{BBEST}"]  # fmt: skip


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
        out.append((f"20261207-0930_test2_{tag}_policies",
                    [*py, "scripts/validate_training.py", "--set", s, "--final", "--workers", "8", "--policies",
                     *POLICIES]))  # fmt: skip
        la = [*py, str(HERE / "lookahead_test.py"), "--set", s, "--final", "--workers", "8"]
        out.append((f"20261207-0930_test2_{tag}_L1", la))
        out.append((f"20261207-0930_test2_{tag}_LA_U1b", [*la, "--actor", U1B]))
    return out


def main() -> None:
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
        with open(HERE / f"{name}.log", "w", encoding="utf-8") as fh:
            rc = subprocess.call([*cmd, "--out", f"experiments/{name}"], cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT)
        _log(f"done {name} rc={rc} {time.time() - t0:.0f} s")
        if rc != 0:
            _log(f"STOP: {name} failed")
            sys.exit(rc)
        _check_tests()
    _log("all stages done")


if __name__ == "__main__":
    main()

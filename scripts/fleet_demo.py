"""FLEETWATCH demo on one PC (D228): a WATCHTOWER hub and three SENTRYs, each running a fake trainer.

    uv run --no-sync python scripts/fleet_demo.py          then open http://127.0.0.1:8791

Everything is real except the training: each SENTRY supervises a small Python process that writes COMMANDER-style
records (plan, rollout, eval, a health warning) into its own temporary experiments/ folder, so the progress bars move,
and Pause / Resume / Stop / Log act on real processes over real TCP connections with the real handshake. Use it to
rehearse the demo or to work on LOOKOUT (`cd fleet-ui && npm run dev`) without a training PC.
Nothing is written into the repository; a fresh token is made up for the demo.
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import read_config_file  # noqa: E402
from src.fleet.sentry.agent import Sentry  # noqa: E402
from src.fleet.watchtower.hub import Watchtower  # noqa: E402

PCS = [
    ("chouf", 80.0),
    ("barouk", 62.0),
    ("qadisha", 45.0),
]  # name, fake decisions per second (×20 below: a run lasts ~30 min)


def fake_trainer(experiments: Path, speed: float) -> None:
    """Write a run folder like COMMANDER's and append records to logs/train.jsonl, like a training would."""
    run = experiments / f"{time.strftime('%Y%m%d-%H%M')}_commander" / "logs"
    run.mkdir(parents=True, exist_ok=True)
    stages = {"calm": 400_000, "windy": 900_000, "full": 1_200_000}

    def write(**rec):
        rec = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "level": "INFO", "proc": "main", **rec}
        with open(run / "train.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        print(
            f"{rec['time']} | {rec['level']:<5} | {rec.get('component', ''):<11} | {rec.get('message', '')}",
            flush=True,
        )

    # Like COMMANDER (D229): the budget leaves out the paused time SENTRY writes into the run folder's pause file, so a
    # pause in LOOKOUT freezes "deadline in". Read here from the file contract, not by importing COMMANDER's clock.
    pause_file = run.parent / read_config_file("training")["budget"]["pause_file"]
    started = time.monotonic()

    def paused_s() -> float:
        try:
            return float(json.loads(pause_file.read_text(encoding="utf-8"))["paused_s"])
        except (OSError, ValueError, KeyError):
            return 0.0

    write(component="ALMANAC", event="plan", message=f"budget 72 h; stages {stages}", stages=stages, hours=72)
    rollout = 0
    for stage, planned in stages.items():
        done = 0
        while done < planned:
            time.sleep(1.0)
            rollout += 1
            done = min(planned, done + int(speed * 20))
            elapsed_h = (time.monotonic() - started - paused_s()) / 3600
            write(component="COMMANDER", event="rollout", stage=stage, decisions=done, planned=planned,
                  decisions_per_s=speed * 20, elapsed_h=round(elapsed_h, 3),
                  eta_h=round((planned - done) / (speed * 20) / 3600, 3), deadline_h=round(72 - elapsed_h, 2), paused_h=round(paused_s() / 3600, 3),
                  message=f"rollout {rollout} of stage {stage}: {done:,} / {planned:,} decisions")  # fmt: skip
            if rollout % 10 == 0:
                write(component="VERDICT", event="eval", decisions=done, return_mean=-1.2 + rollout / 200,
                      baselines={"nearest": -0.45, "do_nothing": -1.63}, message=f"val eval at {done:,} decisions")  # fmt: skip
            if rollout == 25 and speed < 50:
                write(
                    level="WARNING",
                    component="COMMANDER",
                    event="health",
                    message="explained variance flat for 5 updates",
                )
        write(
            component="COMMANDER",
            event="stage_end",
            name=stage,
            decisions=done,
            message=f"stage {stage} done",
        )
    write(component="LOGBOOK", event="model_saved", message="model saved")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--fake-trainer", nargs=2, metavar=("EXPERIMENTS", "SPEED"), help=argparse.SUPPRESS)
    parser.add_argument("--ui-port", type=int, default=8791)
    parser.add_argument("--link-port", type=int, default=8790)
    args = parser.parse_args()
    if args.fake_trainer:
        fake_trainer(Path(args.fake_trainer[0]), float(args.fake_trainer[1]))
        return 0
    token = secrets.token_urlsafe(16)
    base = Path(tempfile.mkdtemp(prefix="fleet-demo-"))
    hub = Watchtower(
        token, "demo-admin", link_host="127.0.0.1", link_port=args.link_port, ui_port=args.ui_port
    )
    hub.start()
    sentries = []
    for name, speed in PCS:
        root = base / name
        (root / "experiments").mkdir(parents=True)
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--fake-trainer",
            str(root / "experiments"),
            str(speed),
        ]
        sentry = Sentry([f"127.0.0.1:{hub.link_address[1]}"], name, command, token, root=root, echo=False)
        sentry.start()
        sentries.append(sentry)
    print(
        f"FLEETWATCH demo: open http://127.0.0.1:{hub.ui_address[1]}  (3 fake training PCs; Ctrl+C ends the demo)"
    )
    if not hub.ui_dir.joinpath("index.html").exists():
        print("LOOKOUT is not built: cd fleet-ui && npm ci && npm run build")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    for sentry in sentries:
        sentry.close()
        sentry._supervisor.kill()
    hub.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

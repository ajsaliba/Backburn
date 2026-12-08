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

# name, real training speed (decisions/s incl. learning), hours already trained when the demo starts.
# The plan is the real one: 72 h x 75 decisions/s = 19.44 M decisions, split calm 10 % / windy 20 % / full 70 % (D210).
# qadisha is slower than the plan, so LOOKOUT shows the "budget ends before the plan" warning.
PCS = [("chouf", 78.0, 30.0), ("barouk", 74.0, 26.5), ("qadisha", 52.0, 12.0)]
TIMELAPSE = 60  # one real second = one training minute, so the bars visibly move during a demo
BUDGET_H = 72.0
STAGES = {"calm": 1_944_000, "windy": 3_888_000, "full": 13_608_000}


def fake_trainer(experiments: Path, speed: float, head_h: float) -> None:
    """Write a run folder like COMMANDER's and append records to logs/train.jsonl, like a training would.

    Time runs TIMELAPSE times faster than the wall clock, starting head_h hours into the run. Like COMMANDER (D229),
    the budget leaves out the paused time SENTRY writes into the run folder's pause file, so a pause in LOOKOUT stops
    the budget. Read here from the file contract, not by importing COMMANDER's clock (the locked architecture)."""
    run = experiments / f"{time.strftime('%Y%m%d-%H%M')}_commander" / "logs"
    run.mkdir(parents=True, exist_ok=True)
    pause_file = run.parent / read_config_file("training")["budget"]["pause_file"]
    started = time.monotonic()

    def write(**rec):
        rec = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "level": "INFO", "proc": "main", **rec}
        with open(run / "train.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        line = (
            f"{rec['time']} | {rec['level']:<5} | {rec.get('component', ''):<11} | {rec.get('message', '')}"
        )
        print(line, flush=True)

    def paused_s() -> float:
        try:
            return float(json.loads(pause_file.read_text(encoding="utf-8"))["paused_s"])
        except (OSError, ValueError, KeyError):
            return 0.0

    def active_h() -> float:  # training hours: head start + time-lapsed active wall time
        return head_h + (time.monotonic() - started - paused_s()) * TIMELAPSE / 3600

    total = sum(STAGES.values())
    write(component="ALMANAC", event="plan", hours=BUDGET_H, stages=STAGES,
          message=f"budget {BUDGET_H:.0f} h x 75 decisions/s = {total:,} decisions")  # fmt: skip
    done_total = int(head_h * 3600 * speed)  # decisions already learned in the head start
    rollout = int(done_total / 3072)
    finished = 0  # decisions of the finished stages: like COMMANDER, a rollout logs the RUN-WIDE counter
    for stage, planned in STAGES.items():
        if done_total >= planned:  # finished during the head start
            write(
                component="COMMANDER",
                event="stage_end",
                name=stage,
                decisions=planned,
                message=f"stage {stage} done",
            )
            done_total -= planned
            finished += planned
            continue
        done, done_total = done_total, 0
        while done < planned:
            time.sleep(1.0)
            rollout += 1
            done = min(planned, done + int(speed * TIMELAPSE))
            h = active_h()
            if h >= BUDGET_H:
                write(
                    level="WARNING",
                    component="COMMANDER",
                    event="deadline",
                    message="budget reached: remaining stages skipped",
                )
                write(component="LOGBOOK", event="model_saved", message="model saved")
                return
            run_done = finished + done  # COMMANDER logs model.num_timesteps (never reset between stages) ...
            write(component="COMMANDER", event="rollout", stage=stage, decisions=run_done, planned=total,
                  decisions_per_s=speed, elapsed_h=round(h, 3), eta_h=round((total - run_done) / speed / 3600, 3),
                  deadline_h=round(BUDGET_H - h, 2), paused_h=round(paused_s() * TIMELAPSE / 3600, 3),
                  message=f"rollout {rollout} of stage {stage}: {run_done:,} / {total:,} decisions, "
                          f"{speed:.0f} decisions/s, elapsed {h:.2f} h, deadline in {BUDGET_H - h:.1f} h")  # fmt: skip
            if rollout % 15 == 0:
                model = -0.62 + min(h, 72) / 300
                write(component="VERDICT", event="eval", decisions=run_done, return_mean=round(model, 3),
                      baselines={"nearest": -0.451, "do_nothing": -1.631}, burned_ha_mean=21.6, escape_rate=0.0,
                      message=f"val eval at {run_done:,} decisions: model {model:.3f}, nearest -0.451")  # fmt: skip
            if rollout % 600 == 0 and speed < 60:
                write(level="WARNING", component="COMMANDER", event="health",
                      message="explained variance below 0.2 for 5 updates")  # fmt: skip
        write(
            component="COMMANDER",
            event="stage_end",
            name=stage,
            decisions=done,  # ... and stage_end the decisions IN the stage
            message=f"stage {stage} done",
        )
        finished += done
    write(component="LOGBOOK", event="model_saved", message="model saved")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--fake-trainer", nargs=3, metavar=("EXPERIMENTS", "SPEED", "HEAD_H"), help=argparse.SUPPRESS
    )
    parser.add_argument("--ui-port", type=int, default=8791)
    parser.add_argument("--link-port", type=int, default=8790)
    args = parser.parse_args()
    if args.fake_trainer:
        fake_trainer(Path(args.fake_trainer[0]), float(args.fake_trainer[1]), float(args.fake_trainer[2]))
        return 0
    token = secrets.token_urlsafe(16)
    base = Path(tempfile.mkdtemp(prefix="fleet-demo-"))
    hub = Watchtower(
        token, "demo-admin", link_host="127.0.0.1", link_port=args.link_port, ui_port=args.ui_port
    )
    hub.start()
    sentries = []
    for name, speed, head_h in PCS:
        root = base / name
        (root / "experiments").mkdir(parents=True)
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--fake-trainer",
            str(root / "experiments"),
            str(speed),
            str(head_h),
        ]
        sentry = Sentry([f"127.0.0.1:{hub.link_address[1]}"], name, command, token, root=root, echo=False)
        sentry.start()
        sentries.append(sentry)
    print(
        f"FLEETWATCH demo: open http://127.0.0.1:{hub.ui_address[1]}  (3 fake training PCs, time-lapse x60; Ctrl+C ends the demo)"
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

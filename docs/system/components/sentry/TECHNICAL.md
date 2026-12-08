# SENTRY — technical reference

`src/fleet/sentry/` · launchers `deploy/training/sentry.{cmd,ps1,sh}` · owner **A** · decision D228 · standard
library only · may import ALMANAC and SIGNAL, never COMMANDER.

## Responsibilities
**Does:** supervise one command (the training) and its whole process tree; read the run's progress from
`experiments/<run>/logs/train.jsonl`; sample CPU / RAM / GPU; keep one connection per hub with backoff; send
heartbeats and events; execute `COMMANDS` it is allowed to.
**Does not:** train, import COMMANDER, listen on the network, accept any command outside the fixed list.

## Code map
| File | What |
|---|---|
| `agent.py` | `Sentry` (public: `start`, `run`, `close`, `status`, `handle`), `main` (CLI); private hub loop, heartbeat loop |
| `_process.py` | `_Supervisor`: start with own process group, pipe output to terminal + ring buffer, pause / resume / stop / kill the tree (Windows: Toolhelp32 + `NtSuspendProcess` / `NtResumeProcess` / `TerminateProcess`; POSIX: `killpg` with SIGSTOP / SIGCONT / SIGINT / SIGKILL) |
| `_progress.py` | `_RunWatcher`: newest run folder created after the start; reads new bytes only; folds `plan`, `rollout`, `stage_end`, `eval`, `model_saved`, `crash`, WARNING+ records |
| `_machine.py` | `_Machine`: CPU from two system-time readings, RAM, `nvidia-smi` |
| `__main__.py` | `python -m src.fleet.sentry` |

## Interfaces
CLI: `python -m src.fleet.sentry --hub IP[:port] [--hub ...] [--name N] [--token T] (--watch | -- <command>)`.
Status dict (one heartbeat): `name host os protocol state pid exit_code command started_at uptime_s paused_s run
machine allowed hubs events time`; `state` ∈ `watching not_started running paused stopping stopped exited`.
`run`: `dir budget_h stages stage stage_decisions stage_planned stage_eta_h decisions planned percent decisions_per_s
elapsed_h eta_h deadline_h paused_h eval message finished crashed`. Reply: `{ok, message, data}`.

Meaning of the run numbers (D252). COMMANDER's `rollout` record carries **run-wide** numbers: `decisions` is
`model.num_timesteps`, which keeps counting across curriculum stages (`reset_num_timesteps=False`), `planned` is the
whole plan and `eta_h` the time the rest of the plan needs; `stage_end.decisions` counts the decisions **in** that stage.
`_RunWatcher` therefore reports `decisions` / `planned` / `percent` for the run and derives the current stage's share:
`stage_decisions = rollout.decisions − Σ finished stages`, `stage_planned` from the plan, `stage_eta_h = (stage_planned −
stage_decisions) / decisions_per_s`. Every non-finite number in a record (`deadline_h = inf` when `budget.stop_at_hours`
is off, `eta_h = inf` at zero speed) becomes `null` (`_finite`): Python's json would write `Infinity`, which a browser
cannot parse, and the hub forwards SENTRY's status unchanged.

## Diagrams
```mermaid
stateDiagram-v2
  [*] --> not_started
  not_started --> running: start()
  running --> paused: pause (tree suspended)
  paused --> running: resume
  running --> stopping: stop (interrupt)
  paused --> stopping: stop (resume, then interrupt)
  stopping --> stopped: exited, or killed after stop_grace_s
  running --> exited: the training ended by itself
  stopped --> [*]
  exited --> [*]
```
The training's states as SENTRY reports them. `watching` (no child) accepts only ping / status / log.

```mermaid
flowchart LR
  subgraph SENTRY process
    HB["heartbeat thread<br/>every 5 s"] --> RW["_RunWatcher.poll()"]
    HB --> MS["_Machine.sample()"]
    HB --> BC["broadcast status"]
    H1["hub thread per --hub<br/>dial · handshake · serve"] --> HD["handle(cmd)"]
    HD --> SUP["_Supervisor"]
    OUT["output thread"] --> RING["500-line buffer"]
  end
  SUP --> TREE["training process tree"]
  TREE --> OUT
  BC --> H1
```
Threads inside SENTRY: none of them ever blocks the training.

## Data and state
Supervisor state + timestamps + paused total; ring buffer of output lines; the run summary; last 20 events; live links.

## Performance
Measured 2026-11-25 on the i5-13420H laptop (Windows 11): status message 1.2–1.5 KB every 5 s per hub (0.3 KB/s);
building it < 0.1 ms with a cached machine sample; a fresh sample with `nvidia-smi` 73 ms, asked every 15 s; pause /
resume round trip through the hub 22–23 ms. Hub + three SENTRYs in one process: 2.9 CPU-seconds in 16 minutes
(~0.3 % of one core). Reading `train.jsonl` costs only the new bytes per heartbeat.

## Configuration
`configs/fleet.yaml` `sentry.*`: `heartbeat_s` 5, `machine_every_s` 5, `gpu_every_s` 15, `reconnect_min_s` 1 →
`reconnect_max_s` 30, `stop_grace_s` 60, `log_buffer_lines` 500, `log_reply_lines` 200, `runs_dir`,
`allowed_commands` (remove `stop` to forbid remote stops on this PC).

## Tests
`tests/test_fleet_sentry.py` (tree pause with a grandchild, stop while paused, natural exit, `train.jsonl` parsing
incl. a half-written line, refusals, watch mode, bounded log, machine sample) and the end-to-end cases in
`tests/test_fleet_watchtower.py`. CI runs both on Ubuntu and Windows (`.github/workflows/fleet.yml`).

## Change recipe
New status field → `Sentry.status` + `fleet-ui/src/lib/types.ts` + `fleet-ui/src/components/PcDetail.tsx`. New record read → `_RunWatcher._apply`
+ a test. New command → `/fleet-dev`.

## Known limits and next steps
Pause writes `<run>/pause_ledger.json` so COMMANDER's budget leaves the pause out (D229, `_write_ledger`: after the
pause, before and after the resume, before stopping a paused run, and from the heartbeat while the run folder did not
exist yet); a hard kill of SENTRY (Task Manager)
leaves the training running unreported; a stop loses the work since the last checkpoint; `train.ps1`'s results zip
is not built after a remote stop (run `collect.cmd`).

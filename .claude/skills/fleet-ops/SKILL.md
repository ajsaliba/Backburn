---
name: fleet-ops
description: Run FLEETWATCH during a training run (D228) — set up the shared token, start WATCHTOWER on the admin PCs, start the training under SENTRY on each training PC by the admin PC's IP address, and pause / resume / stop / read the log of a training PC from LOOKOUT. Use when someone asks how to watch or control the training PCs, a training PC does not appear in LOOKOUT, a command is refused, or the demo of the monitoring system must be rehearsed.
---

# Operating FLEETWATCH (D228)

Read `docs/how-fleet-works.md` for the why and `docs/FLEETWATCH_GUIDE.md` for every screen (with screenshots).
Numbers: `configs/fleet.yaml`.

## Set up once
1. **Token** (admin PC, repo root): `deploy\fleet\watchtower.cmd --new-token` → `.fleet-token`. Copy that file into
   the package folder of every training PC and the repo of every other admin PC. Never commit it (gitignored), never
   paste it into a chat or a PR. Lost or leaked: `--new-token --force` and copy again.
2. **Admin PC**: `deploy\fleet\watchtower.cmd` (Linux/macOS: `deploy/fleet/watchtower.sh`). First run builds LOOKOUT
   and asks once for the firewall rule (TCP 8790 in). It prints the IPs training PCs must use.
3. **Training PC** (package folder, after `install.cmd`): `sentry.cmd -Hub <admin IP> -Seed <N>` instead of
   `train.cmd -Seed <N>`. Two admin PCs: `-Hub 192.168.1.20,192.168.1.21`. Linux: `./sentry.sh --hub <ip> --seed N`.
   A run already started with train.cmd: `sentry.cmd -Hub <ip> -Watch` (reports only, cannot pause or stop).
4. Open http://127.0.0.1:8791 on the admin PC.

## Commands (LOOKOUT buttons → SENTRY)
| Button | What happens on the training PC | Undo |
|---|---|---|
| Pause | every process of the run is suspended (no CPU / GPU time; GPU memory stays allocated) | Resume |
| Resume | the processes continue where they were | — |
| Stop | interrupt, then the process tree is killed after `stop_grace_s` (60 s); asks for confirmation | none: a new run starts from zero; saved checkpoints stay |
| Log | the last 200 lines the training printed | — |
| Ping | round trip check | — |

A pause pauses the 72-hour budget too (D229): SENTRY writes `experiments/<run>/pause_ledger.json`, COMMANDER leaves the
paused time out (a 2-hour pause at hour 30 → the run ends at wall-clock hour 74). Check: the card shows
"budget clock paused" while paused; `training_check.json` reports `paused_hours`.
A training PC can forbid remote stops: remove `stop` from `sentry.allowed_commands` in its `configs/fleet.yaml`.

## When something is wrong
| Symptom | Cause → fix |
|---|---|
| SENTRY prints `not reachable (... timed out / refused)` | wrong IP, hub not running, or firewall: check the IP WATCHTOWER printed; `Test-NetConnection <ip> -Port 8790` from the training PC; add the rule from watchtower.ps1 |
| SENTRY prints `refused: the hub does not know the fleet token` / hub prints `does not know the fleet token` | different `.fleet-token` files: copy the admin PC's file again |
| PC card says `no heartbeat` | no message for `offline_after_s` (20 s): network drop or PC asleep. SENTRY reconnects by itself (≤ 30 s) |
| PC card says `disconnected` | the connection closed: SENTRY window closed, PC rebooted, or hub restarted (it reconnects) |
| button greyed out | the command does not fit the state (e.g. Resume while running), the PC is not online, or it is not allowed there |
| LOOKOUT shows the placeholder page | not built: `cd fleet-ui && npm ci && npm run build` |
| closing SENTRY's window | stops the training too (as closing train.cmd did). Never kill SENTRY from Task Manager: the training would keep running without a reporter |

## Rehearse without a training PC
`uv run --no-sync python scripts/fleet_demo.py` → http://127.0.0.1:8791: a real hub and three real SENTRYs with fake
trainers (~30 min runs). Everything works as in the real thing (pause, stop, log, events).

## Rules
- Never widen `ui.host` beyond 127.0.0.1 casually: anyone who reaches LOOKOUT can stop a 72-hour run.
- The link is signed, not encrypted: fine for training numbers on the campus LAN; don't run it over the open internet.
- Never report a stopped / paused run's numbers without saying it was paused or stopped (hard rule 5).

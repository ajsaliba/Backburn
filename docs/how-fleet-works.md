# How FLEETWATCH works (D228)

FLEETWATCH lets the admin PCs watch the training PCs and send them commands (pause, resume, stop, show log) over the
local network, by IP address. It does not train, simulate or change any result: it watches the training from outside
and can pause or stop it.

## 1. The problem
The real training is two 72-hour runs on two PCs (D212). Before FLEETWATCH, checking a run meant walking to the PC,
and pausing it for a demo meant pressing Ctrl+C, which ends the run with no way to resume it. FLEETWATCH fixes both:
every run is visible from the admin's desk, and it can be paused and resumed.

## 2. The four components
| Component | Where it runs | Code | Job |
|---|---|---|---|
| **SENTRY** | each training PC, in a terminal | `src/fleet/sentry/`, `deploy/training/sentry.*` | runs the training, reports it, obeys commands |
| **WATCHTOWER** | each admin PC | `src/fleet/watchtower/`, `deploy/fleet/` | accepts training PCs, keeps their status, forwards commands |
| **LOOKOUT** | the admin's browser | `fleet-ui/` | the console: fleet list, selected PC, budget strip, commands |
| **SIGNAL** | inside both | `src/fleet/signal.py` | the protocol: handshake, signed messages, command list |

```
 training PC                                              admin PC
 ┌───────────────────────────────┐  TCP 8790, by IP  ┌────────────────────────┐ HTTP+SSE ┌─────────┐
 │ SENTRY ── child ──► train.ps1 │ ────────────────► │ WATCHTOWER             │ 127.0.0.1│ LOOKOUT │
 │   ▲ reads logs/train.jsonl    │  status ↑ cmd ↓   │  every PC's status     │ ───────► │ browser │
 └───────────────────────────────┘  (SIGNAL sealed)  └────────────────────────┘ ◄─────── └─────────┘
```
Each component has a plain and a technical page in `docs/system/components/<id>/`.

![LOOKOUT: the fleet on the left, the selected training PC with its 72-hour budget strip on the right](figures/fleet/01-overview-dark.png)

*LOOKOUT with three demo PCs (`scripts/fleet_demo.py`). Every screen, step by step and with screenshots: [FLEETWATCH guide](FLEETWATCH_GUIDE.md).*

## 3. Setting it up (once)
1. **Token.** On an admin PC, in the repo: `deploy\fleet\watchtower.cmd --new-token`. This writes `.fleet-token` (a
   random 43-character secret, gitignored). Copy that file into the package folder of each training PC.
2. **Admin PC.** `deploy\fleet\watchtower.cmd`. On the first run it builds LOOKOUT (needs Node.js) and asks once, in
   an administrator prompt, to let TCP 8790 in through the Windows firewall. It prints the addresses to use, for
   example `training PCs dial: 192.168.1.20:8790`.
3. **Training PC.** In the package folder: `sentry.cmd -Hub 192.168.1.20 -Seed 0` (instead of `train.cmd -Seed 0`).
   With two admin PCs: `-Hub 192.168.1.20,192.168.1.21`. On Linux: `./sentry.sh --hub 192.168.1.20 --seed 0`.
4. **Watch.** Open http://127.0.0.1:8791 on the admin PC.

Rehearse on one PC without any training: `uv run --no-sync python scripts/fleet_demo.py` starts a hub and three
SENTRYs with fake trainers.

## 4. Why the training PC dials the admin PC
The training PC opens the connection, so nothing on a training PC listens on the network: a training PC cannot be
attacked through FLEETWATCH, and it needs no firewall change. Only the admin PC opens one port (8790). A training PC
can report to several admin PCs; each one runs its own WATCHTOWER.

## 5. The handshake and the seals (SIGNAL)
Both sides know the same token. Neither ever sends it:
1. SENTRY sends a random number `nonce_s`.
2. WATCHTOWER answers with its own `nonce_h` and `HMAC(token, "hub|" + nonce_s + "|" + nonce_h)`. Only someone who
   knows the token can compute that, so SENTRY now knows it reached the real hub.
3. SENTRY answers `HMAC(token, "sentry|" + nonce_h + "|" + nonce_s)`. Now the hub knows the PC is one of ours.
4. Both compute a key for this connection only: `HMAC(token, "session|" + nonce_s + "|" + nonce_h)`.

Every later message is `{seq, body, mac}`: `seq` counts up by exactly one, and `mac` is the HMAC of the direction,
`seq` and body under the session key. A changed letter breaks the MAC. A replayed message has an old `seq`. A message
copied from the other direction has the wrong direction label. Any of these closes the connection.

Worked example: an attacker on the LAN records the hub's sealed `pause` (seq 7) and sends it again an hour later. The
SENTRY expects seq 213, sees 7, and drops the connection. The attacker cannot make seq 213 either, because the session
key needs the token. Messages are signed but **not encrypted**, so the training numbers can be read on the LAN.

## 6. Pause, resume and stop: the whole process tree
`train.ps1` starts `uv`, which starts Python, which starts up to 12 simulator workers. SENTRY acts on all of them:
- **Windows:** a snapshot of every process and its parent (Toolhelp32) gives the tree. `NtSuspendProcess` /
  `NtResumeProcess` (what Process Explorer's "Suspend" calls) pause and resume each process. Stop sends Ctrl+Break to
  the training's own process group (SENTRY is not in it), then `TerminateProcess` on the tree after 60 s.
- **Linux / macOS:** the training starts in its own process group; SIGSTOP / SIGCONT / SIGINT / SIGKILL go to the whole
  group at once.

A paused run uses no CPU and no GPU time, but its GPU memory stays allocated. Two things to say out loud:
- **A pause pauses the 72-hour budget too (D229)**: see §6b.
- **Stop is final**: COMMANDER has no resume, so a stopped run restarts from zero. The checkpoints already saved stay
  in `experiments/<run>/checkpoints/`, but `train.ps1` does not build its results zip after a remote stop (run
  `collect.cmd`).

## 6b. A pause pauses the 72-hour budget (D229)
COMMANDER stops a run when its budget (`budget.hours`, 72) is used up (`budget.stop_at_hours`). That budget used to
be plain wall-clock time, which keeps running while the processes are suspended. Now it is counted on the run's own
clock, `_RunClock` (`src/agents/_clock.py`): **wall-clock time minus paused time**.

A suspended process cannot measure its own suspension, so the one who paused it writes it down:

```
admin presses Pause ──► SENTRY suspends the tree ──► writes pause_ledger.json {paused: true, paused_s: <before>}
admin presses Resume ─► SENTRY writes {paused: false, paused_s: <total incl. this pause>} ──► THEN resumes the tree
training wakes up ────► its next deadline check re-reads the file: active time = wall − paused_s
```

- The file is `experiments/<run>/pause_ledger.json` (`configs/training.yaml` `budget.pause_file`), written
  atomically (temporary file + rename, retried for ~1 s because Windows refuses to replace a file another process
  is reading).
- Writing **before** resuming matters: the training's first look after waking already holds the right total, so the
  deadline can never fire because of the pause itself.
- The total only grows; a smaller or half-written value is ignored.
- Everything that shows time leaves the pause out: `deadline_h`, elapsed, speed and ETA in the rollout log, LOOKOUT's
  "deadline in", and `training_check.json` `run_hours` (with `paused_hours` beside it).

Worked example: a run paused for 2 h at hour 30 still learns for 72 h and ends at wall-clock hour 74. Measured in
`tests/test_fleet_sentry.py::test_pause_also_pauses_the_training_budget_clock`: a 1.5 s pause leaves the budget
clock 1.3–2.2 s behind the wall clock.

## 7. What SENTRY reports, and from where
SENTRY imports nothing from COMMANDER (the locked architecture, D169). It reads the file COMMANDER already writes for
people, `experiments/<run>/logs/train.jsonl` (D213), and only reads the bytes added since the last heartbeat:
- `plan` gives the stages and their sizes, so the total of the whole run;
- `rollout` gives the current stage, the run-wide decision count (COMMANDER's step counter keeps counting across
  stages), the speed, the time the rest of the plan needs and the time to the deadline;
- `stage_end` gives the decisions done in each finished stage; so the current stage's share = run-wide count − the
  finished stages, and its time left = what is left of it / the speed (D252; before, the run-wide count was added to
  the finished stages, counting them twice from the second stage on);
- a number COMMANDER logs as infinite (`deadline_h` with no stop at the budget) is sent as unknown (`null`): the browser
  could not read `Infinity`;
- `eval` gives the last validation return, next to the `nearest` baseline (hard rule 2: never a result alone);
- `crash`, `model_saved` and any WARNING line become events in LOOKOUT.

## 8. LOOKOUT and its safety checks
LOOKOUT is a master-detail console in the project's "Fireline" look (the viewer's surfaces, labels, heat line and
hazard band, D252): the fleet on the left (four counters, one row per PC, keyboard navigable, fleet events under it),
the selected PC on the right (Pause / Resume, Stop, Ping; tabs Overview, Training log, Events; five status cards).
Its centre is the **72-hour budget strip**: used time as the heat line, paused time in amber hatching as not counted,
what is left, and a warning when the budget will end before the plan. The page keeps the last 10 minutes of each PC's
numbers for sparklines (in the browser only), refreshes the log every 5 s while it is open (a **quiet** command for the
hub: not echoed, not stored, no push), shows every command's answer as a toast (done, waiting, not done), and asks for
the PC's name before a stop. Screens: [FLEETWATCH guide](FLEETWATCH_GUIDE.md); its architecture:
[LOOKOUT technical reference](system/components/lookout/TECHNICAL.md).

WATCHTOWER serves LOOKOUT on 127.0.0.1 only: anyone who can open the page can stop a run, so other PCs on the LAN
cannot reach it. Even on the admin PC, a web page from another site open in the same browser could try to send a
command (cross-site request forgery), or reach the hub through a DNS name pointing to 127.0.0.1 (DNS rebinding). So a
command is accepted only with a local `Host`, no foreign `Origin`, and the header `X-Fleet-UI: 1`, which another site
cannot add without the browser asking the hub first (a CORS preflight the hub never approves).

## 9. Costs (measured 2026-11-25, i5-13420H laptop, Windows 11)
| What | Measured |
|---|---|
| status message per PC | 1.2–1.5 KB every 5 s (0.3 KB/s per hub) |
| snapshot of 3 PCs to the browser | 6.0 KB, at most 2 per second |
| ping through the page's API | 1.6 ms median, 2.4 ms p95 |
| pause / resume round trip | 22–23 ms |
| hub + 3 SENTRYs, CPU | 2.9 CPU-s in 16 min ≈ 0.3 % of one core |
| `nvidia-smi` sample | 73 ms, every 15 s |
The training does not notice: SENTRY's threads only read a file and send a kilobyte every 5 s.

## 10. Numbers and where they live
All in `configs/fleet.yaml` (🟡: operating choices, not physics; listed in `docs/knowledge/assumptions.md`).

## 11. Tests and CI
`tests/test_fleet_signal.py`, `tests/test_fleet_sentry.py`, `tests/test_fleet_watchtower.py`, `tests/test_run_clock.py`
(34 tests: handshake and tampering, tree pause with a grandchild, stop, `train.jsonl` parsing, the HTTP API with its
refusals, two hubs, reconnect, both command lines as separate processes, the pause-aware budget clock and a real
child whose budget must not lose a paused 1.5 s); `fleet-ui` `npm test` (8 tests: formatting, button rules, the
budget view, the sparkline history, evaluation next to the rule). `.github/workflows/fleet.yml` runs the Python tests
on Ubuntu and Windows, builds and tests LOOKOUT, and runs the demo fleet as an end-to-end smoke test. Skills:
`/fleet-ops` (operating), `/fleet-dev` (changing the code).

## 12. Known limits
- One shared token for the whole fleet; a leaked token means `--new-token --force` and copying it again.
- Signed, not encrypted: use it on the campus or home LAN, not across the internet.
- The hub's history lives in memory: restarting WATCHTOWER forgets past events, and the PCs reconnect within 30 s.
- Killing SENTRY from Task Manager leaves the training running unreported (closing its window stops both).

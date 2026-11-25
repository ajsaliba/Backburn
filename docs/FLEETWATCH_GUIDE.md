# FLEETWATCH guide: watching and commanding the training PCs (D228, D229)

This guide shows how to use **LOOKOUT**, the page an admin opens to follow every training run and to pause, resume or
stop one, screen by screen. How the system works inside (the components, the handshake, the process tree) is in
[how FLEETWATCH works](how-fleet-works.md). A short checklist for the day of a run is in the skill `/fleet-ops`.

The screenshots were taken on 2026-11-25 on a Windows 11 laptop (1440 × 900 browser window, 390 px for the phone view)
with `scripts/fleet_demo.py`: a real WATCHTOWER hub and three real SENTRY agents, each supervising a small fake trainer
that writes COMMANDER-style progress records. To keep a demo lively, the fake trainers run at **60× time-lapse**
(one real second = one training minute) and start 12–30 training hours into their runs; everything else (the
handshake, the commands, the pause of the processes, the budget clock) is the real thing. The network addresses on
the "no PC yet" screen were replaced by example addresses.

## 1. Before the first run (once)

| Where | What | Command |
|---|---|---|
| Admin PC, repository root | Create the shared secret (`.fleet-token`, never committed) | `deploy\fleet\watchtower.cmd --new-token` |
| Every training PC | Copy `.fleet-token` into the package folder (next to `train.cmd`) | copy the file |
| Admin PC | Start the hub. First run: builds LOOKOUT and asks once (administrator prompt) to let TCP 8790 in | `deploy\fleet\watchtower.cmd` |
| Admin PC | Open LOOKOUT | http://127.0.0.1:8791 |
| Each training PC | Start the training **through SENTRY** instead of `train.cmd` | `sentry.cmd -Hub <admin IP> -Seed 0` |

The hub prints the addresses the training PCs can use. With two admin PCs, give both:
`sentry.cmd -Hub 192.168.1.20,192.168.1.21 -Seed 1`. A run that was already started with `train.cmd` can still be
reported (not controlled): `sentry.cmd -Hub <admin IP> -Watch`.

### The page before any PC connects

![LOOKOUT with no training PC connected: three numbered setup steps and the command to copy](figures/fleet/09-getting-started.png)

*Figure 1. A hub with no PC yet. The three steps are the real sequence; step 3 shows the exact command for this hub
with a copy button. (Example addresses.)*

## 2. The console at a glance

![LOOKOUT overview in dark mode: fleet list on the left, the selected PC chouf on the right with its budget strip, curriculum, metrics and machine load](figures/fleet/01-overview-dark.png)

*Figure 2. The overview. Left: the fleet. Right: the selected PC.*

| Area | What it tells you |
|---|---|
| **Top bar** | The hub's name and whether the page's live link to it is up (green "Live"). The fleet in four numbers: online, training, paused, need attention (red when above 0). The theme switch (system, dark, light). |
| **Training PCs** (left) | One row per PC: a coloured dot (green training, yellow paused, red needs attention, grey idle), what it is doing, its overall progress and its stage and speed. Click a row, or use ↑ ↓ when the list has focus. The selection stays in the address (`#pc=chouf`), so a reload keeps it. |
| **Fleet events** (left, bottom) | Everything that happened on every PC, newest first: connections, every admin command and its result, warnings from the training, crashes, finished runs. |
| **PC header** (right) | Name, state, address, operating system, when it last reported. The commands: Pause training / Resume training (one button, it changes with the state), Stop, Ping. A button is greyed out when the command does not fit the state or the PC is not online. |
| **Tabs** | Overview, Training log, Events (this PC only). |

### Reading the 72-hour budget strip

The strip is the training's budget (`configs/training.yaml` `budget.hours`, 72). Its parts:

| Part | Meaning |
|---|---|
| Solid yellow | **Used**: hours the run has really trained. Paused time is not in it (D229). |
| Hatched yellow | **Paused, not counted**: time the run was paused. It does not use the budget. |
| Dark | **Left**: budget remaining. |
| Header, right | "39 h 33 min left", or **"Clock stopped while paused"** during a pause. |
| Plan needs | The time the remaining planned decisions need at the current speed. |

The ticks are at 18, 36 and 54 h. Under the strip: **Curriculum** (each stage's share of the plan and how much of it is
done, the current stage in bold), then four metrics with 10-minute sparklines (speed, time left in the stage, last
validation return **next to the nearest rule**, GPU load), then the machine (processor, memory, GPU memory and
temperature; red from 85 °C).

### When the plan will not fit

![qadisha selected: the budget strip warns that at the current speed only about 69 % of the planned decisions will be learned](figures/fleet/02-budget-warning.png)

*Figure 3. `qadisha` trains at 52 decisions/s, below the 75 the plan assumed. LOOKOUT compares "Plan needs" with
"Left" and warns early: only about 69 % of the planned decisions fit in the budget. COMMANDER still saves the model
when the budget ends (`budget.stop_at_hours`); the warning gives the team time to decide (for example to measure the
machine and adjust `budget.decisions_per_s` for the next run).*

## 3. Pausing and resuming a run

**Pause training** suspends every process of the run on that PC: `train.ps1`, `uv`, Python and all its simulator
workers. They keep their memory (including the GPU's) but use no processor or GPU time. **The 72-hour budget is
paused too**: SENTRY records the paused time in the run folder (`pause_ledger.json`) and the training leaves it out of
its budget (D229, [how FLEETWATCH works §6b](how-fleet-works.md#6b-a-pause-pauses-the-72-hour-budget-d229)).

![chouf paused: yellow notice explaining the pause, the budget strip header reads Clock stopped while paused, the event feed shows the pause command](figures/fleet/03-paused.png)

*Figure 4. `chouf` paused. The notice says how long it has been paused and confirms the budget is paused too. The
strip's header reads "Clock stopped while paused" and a thin yellow line marks where the clock stopped; "Used" stays
at 31 h 48 min for as long as the pause lasts. The speed sparkline drops to 0. The event feed records who paused it
and what SENTRY answered: "pause → paused (2 processes suspended); the 72-h budget clock is paused too".*

![chouf resumed: the budget strip shows a hatched segment of 1 h 53 min paused, not counted, beside the used time](figures/fleet/04-resumed.png)

*Figure 5. After **Resume training**. The hatched part is the pause (1 h 53 min of time-lapsed demo time), shown as
"Paused, not counted"; "Used" only moved on by the time trained since. The toast and the event feed say "resumed (2
processes); the pause is left out of the 72-h budget". On a real PC, a 2-hour pause at hour 30 makes the run end at
wall-clock hour 74 instead of 72, with the full 72 hours of training.*

Good to know:

- A pause is safe for days: nothing is lost, the run continues exactly where it was.
- GPU memory stays taken while paused. To free the GPU completely, the run would have to be stopped.
- In the PC's terminal, SENTRY prints every command, so whoever sits at that PC sees "admin-1: pause → paused …".
- "Paused in total" (Machine panel) is real time on the PC; the budget strip shows the same pause in training time
  (identical on a real PC; different in the demo because of the time-lapse).

## 4. Reading the training log

![Training log tab: the last lines of chouf's training output in monospace, with a filter field, Follow the end and Refresh](figures/fleet/05-log.png)

*Figure 6. The **Training log** tab shows the last 200 lines the training printed, refreshed every 5 seconds while the
tab is open. "Follow the end" keeps the newest line in view; the filter keeps only lines containing a word (try
`WARNING`, `eval` or `stage`). Warnings are yellow, errors and tracebacks red. Note the gap between 16:38:17 and
16:39:50: that is the pause of Figure 4, when the processes printed nothing because they were suspended.*

## 5. Stopping a run

![The Stop dialog over the log: what stopping means, and a field where the PC's name must be typed before Stop training is enabled](figures/fleet/06-stop-dialog.png)

*Figure 7. Stop is the one command that cannot be undone, so it asks for the PC's name. The **Stop training** button
stays disabled until the name matches exactly; Esc or Cancel closes the dialog.*

What a stop does: SENTRY sends the training an interrupt (Ctrl+Break on Windows), waits up to 60 seconds
(`sentry.stop_grace_s`), then ends the whole process tree. The run folder and its checkpoints stay; COMMANDER has no
resume, so a new run starts from zero. After a remote stop, `train.ps1` does not build its results zip: run
`collect.cmd` on that PC. A PC can refuse remote stops altogether (remove `stop` from `sentry.allowed_commands` in its
`configs/fleet.yaml`); LOOKOUT then says "This PC does not accept a remote stop".

## 6. Light theme and the phone view

![LOOKOUT in the light theme: the same layout on a cool grey background with darker accent colours](figures/fleet/07-light.png)

*Figure 8. Light theme (top-right switch: follow the system, dark, light; remembered in this browser). The accent
darkens so every text keeps its contrast in daylight or on a projector.*

<img src="figures/fleet/08-mobile.png" alt="LOOKOUT at phone width: top bar, fleet list, then the selected PC with its commands, budget strip, curriculum and metrics stacked in one column" width="300">

*Figure 9. At phone width the page becomes one column: the fleet, then the selected PC. LOOKOUT only listens on the
admin PC itself (127.0.0.1), so a phone sees it only through that PC (for example by remote desktop); this layout
also serves a narrow window beside the training log.*

## 7. When something looks wrong

| You see | It means | Do |
|---|---|---|
| Top bar: red dot, "Hub not answering, retrying" and a red banner | The page lost WATCHTOWER | Is the hub window still open? The page reconnects by itself |
| A PC row says **No heartbeat** (red) | No message from the PC for 20 s | Network or sleeping PC. SENTRY reconnects within 30 s; the numbers shown are its last report |
| A PC row says **Disconnected** (red) | The connection closed | SENTRY's window was closed, the PC restarted, or the hub restarted |
| **Crashed** (red) and a red notice | The training stopped with an error | Open the Training log: the traceback is at the end |
| **Exited with code N** | The training ended by itself with an error code | Training log, then `logs/` in the run folder |
| A PC never appears | Wrong address, firewall, or a different token | SENTRY's terminal says which: "not reachable" (address or firewall) or "refused: the hub does not know the fleet token" (copy `.fleet-token` again) |
| "The budget clock will be told as soon as the run folder exists" | Paused during the first seconds, before COMMANDER created its run folder | Nothing: SENTRY writes the pause into the folder as soon as it exists |
| Pause / Resume greyed out | The command does not fit the state, or the PC is not online | Wait for the PC to come back online |

## 8. Rehearsing the demo

```
uv run --no-sync python scripts/fleet_demo.py        then open http://127.0.0.1:8791
```

Three fake training PCs appear: `chouf` (30 h into its run), `barouk` (26.5 h) and `qadisha` (12 h, slower than the
plan, so it shows the warning of Figure 3). A good five-minute story for the presentation:

1. Figure 2: the fleet at a glance; select `chouf`; read the strip, the curriculum and the evaluation next to the rule.
2. Pause `chouf` (Figure 4): the clock stops; open its log and show that it stopped printing.
3. Resume (Figure 5): the hatched part appears; explain why the 72 hours are not shortened.
4. Select `qadisha` (Figure 3): the early warning that the plan does not fit.
5. Open Stop (Figure 7) and cancel: why it asks for the name.

## 9. Where things are

| Need | Look at |
|---|---|
| How it works inside, the handshake, the costs | [how-fleet-works.md](how-fleet-works.md) |
| Each component, plain and technical | `docs/system/components/{sentry,watchtower,lookout,signal}/` |
| Every number (ports, heartbeat, grace time, pause file) | `configs/fleet.yaml`, `configs/training.yaml` `budget`, [assumptions](knowledge/assumptions.md) |
| Decisions | `PROJECT.md` §16 D228 (FLEETWATCH) and D229 (pause = pause the budget) |
| Skills | `/fleet-ops` (operating), `/fleet-dev` (changing the code) |
| Refreshing these screenshots | start the demo, open LOOKOUT at 1440 × 900, follow §8, save into `docs/figures/fleet/` |

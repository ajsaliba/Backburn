# FLEETWATCH guide: watching and commanding the training PCs (D228, D229, D252)

This guide shows how to use **LOOKOUT**, the page an admin opens to follow every training run and to pause, resume or
stop one, screen by screen. How the system works inside (the components, the handshake, the process tree) is in
[how FLEETWATCH works](how-fleet-works.md); how LOOKOUT itself is built is in its
[technical reference](system/components/lookout/TECHNICAL.md). A short checklist for the day of a run is in the skill
`/fleet-ops`.

The screenshots were taken on 2026-12-08 on a Windows 11 laptop (1440 × 900 browser window, 390 px for the phone view)
with `scripts/fleet_demo.py`: a real WATCHTOWER hub and three real SENTRY agents, each supervising a small fake trainer
that writes progress records in exactly COMMANDER's format (run-wide decision counts, D252). To keep a demo lively,
the fake trainers run at **60× time-lapse** (one real second = one training minute) and start 12–30 training hours
into their runs; everything else (the handshake, the commands, the pause of the processes, the budget clock) is the
real thing. The network addresses and the port on the "no PC yet" screen were replaced by example values.

LOOKOUT has the look of the project's viewer and website (the "Fireline" look, D205/D206, applied to LOOKOUT by D252):
char surfaces with faint contour lines, ash text, Nomex yellow for the interface, the ember-to-yellow **heat line** for
progress, small-capital data labels, and a yellow-and-char **hazard band** only on things an admin must see at once.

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

![LOOKOUT with no training PC connected: three numbered yellow steps and the command to copy](figures/fleet/09-getting-started.png)

*Figure 1. A hub with no PC yet. The three steps are the real sequence; step 3 shows the exact command for this hub
with a copy button. (Example addresses.)*

### The first visit: Help

![The Help dialog: states and their colours, the budget strip, the four commands and the keys](figures/fleet/10-help.png)

*Figure 2. On the first visit in a browser, LOOKOUT opens **Help** once by itself (like the viewer's Brain mode help).
It explains the four state colours, how to read the budget strip, what each command does and the keys. It opens again
from **Help** in the top bar or with the <kbd>?</kbd> key, and closes with **Got it** or <kbd>Esc</kbd>.*

## 2. The console at a glance

![LOOKOUT overview in dark mode: the fleet on the left, the selected PC chouf on the right with five status cards, the budget strip, the curriculum and the machine](figures/fleet/01-overview-dark.png)

*Figure 3. The overview. Left: the fleet. Right: the selected PC. Each panel is a floating surface 8 px from its
neighbours, as in the viewer.*

| Area | What it tells you |
|---|---|
| **Top bar** | The project's mark, *Wildfire RL · Lookout*, and the hub as a pill: a pulsing green dot and "Live" while the page's link to the hub is up. **Help** and the theme switch (system, dark, light) on the right. The thin **heat line** along its bottom edge is the fleet's mean progress (hover it for the number). |
| **Training PCs** (left) | Four counters: online, training, paused, alerts (red when above 0). Then one row per PC: a coloured dot (green training, amber paused, red needs an admin, grey idle), its state in the same colour, its stage and speed, its overall progress and a thin heat line. Click a row, or use <kbd>↑</kbd> <kbd>↓</kbd> <kbd>Home</kbd> <kbd>End</kbd> when the list has focus. The selection stays in the address (`#pc=chouf`), so a reload keeps it. |
| **Fleet events** (left, bottom) | Everything that happened on every PC, newest first, on a timeline: connections, every admin command and its result, warnings from the training (amber chip), crashes (red chip), finished runs. |
| **PC header** (right) | Name, state chip, address, operating system, when it last reported, the run folder. The commands: **Pause training** / **Resume training** (one yellow button that changes with the state), **Stop**, **Ping**. A button is greyed out when the command does not fit the state, the PC is not online, or a command to this PC is still on its way. |
| **Tabs** | Overview, Training log, Events (this PC only). The chosen tab is tinted yellow, like the viewer's view bar. |

### The five status cards

| Card | Meaning |
|---|---|
| **Progress** | Share of the whole plan done (finished stages + the current one), with the decision counts. |
| **Speed** | Decisions per second, with a sparkline of the last 10 minutes (it drops to 0 during a pause). |
| **Stage ends in** | Time the rest of the **current stage** needs at the current speed; the stage's name is in the chip and its own counts below. (Before D252 this card showed the time left for the whole plan by mistake.) |
| **Validation** | The last validation return, with a chip giving the difference to the `nearest` rule (green when the model does better, amber when worse); the rule's own return is under it. Never a result without its baseline (hard rule 2). |
| **GPU load** | Utilisation of the first GPU, with its sparkline. |

### Reading the 72-hour budget strip

The strip is the training's budget (`configs/training.yaml` `budget.hours`, 72). Its parts:

| Part | Meaning |
|---|---|
| Heat line (ember → yellow) | **Used**: hours the run has really trained. Paused time is not in it (D229). |
| Amber hatching | **Paused, not counted**: time the run was paused. It does not use the budget. |
| Empty | **Left**: budget remaining. |
| Header, right | "41 h 34 min left", or an amber chip **"Clock stopped while paused"** during a pause. |
| Rest of the plan needs | Time the remaining planned decisions need at the current speed (amber when it is more than what is left). |

The ticks are at 18, 36 and 54 h. Under the strip: the **Curriculum** (each stage's share of the plan and how much of
it is done; finished stages carry ✓, the current one "· now" in yellow; under it COMMANDER's last progress line) and the
**Machine** (processor, memory, GPU memory and temperature in blue, red from 85 °C; how long SENTRY has run, the total
paused time, the process id and how many hubs it reports to).

### When the plan will not fit

![The budget panel of qadisha: the strip, and the amber note that at the current speed only about 69 % of the planned decisions will be learned](figures/fleet/02-budget-warning.png)

*Figure 4. `qadisha` trains at 52 decisions/s, below the 75 the plan assumed. LOOKOUT compares "Rest of the plan needs"
with "Left" and warns early: only about 69 % of the planned decisions fit in the budget. COMMANDER still saves the model
when the budget ends (`budget.stop_at_hours`); the warning gives the team time to decide (for example to measure the
machine and adjust `budget.decisions_per_s` for the next run).*

## 3. Pausing and resuming a run

**Pause training** suspends every process of the run on that PC: `train.ps1`, `uv`, Python and all its simulator
workers. They keep their memory (including the GPU's) but use no processor or GPU time. **The 72-hour budget is
paused too**: SENTRY records the paused time in the run folder (`pause_ledger.json`) and the training leaves it out of
its budget (D229, [how FLEETWATCH works §6b](how-fleet-works.md#6b-a-pause-pauses-the-72-hour-budget-d229)).

![qadisha paused: amber notice explaining the pause, the budget header reads Clock stopped while paused, the fleet's paused counter is 1 and the event feed shows the pause command](figures/fleet/03-paused.png)

*Figure 5. `qadisha` paused. Its dot turns amber and breathes; the Paused counter shows 1. The amber notice says how
long it has been paused (counted on the training PC's own clock, so a clock difference between the two PCs never shows
up as pause time) and confirms the budget is paused too. The strip's header reads "Clock stopped while paused" and a
thin amber line marks where the clock stopped. The event feed records who paused it and what SENTRY answered: "pause →
paused (2 processes suspended); the 72-h budget clock is paused too".*

![qadisha resumed: green Training again, a toast in the corner says Resumed (2 processes); the pause is left out of the 72-h budget](figures/fleet/04-resumed.png)

*Figure 6. After **Resume training**. Every command answers in a toast in the bottom-right corner: a green bar when it
was done, red when the PC refused (for example "cannot pause: training is stopped"), grey **waiting** when the command
was sent but the PC did not answer within 5 seconds (it may still act; watch its state). Here: "Resumed (2 processes);
the pause is left out of the 72-h budget". The paused time is shown under "Paused, not counted"; on a real PC a 2-hour
pause at hour 30 makes the run end at wall-clock hour 74 instead of 72, with the full 72 hours of training.*

Good to know:

- A pause is safe for days: nothing is lost, the run continues exactly where it was.
- GPU memory stays taken while paused. To free the GPU completely, the run would have to be stopped.
- In the PC's terminal, SENTRY prints every command, so whoever sits at that PC sees "admin-1: pause → paused …".
- "Paused in total" (Machine panel) is real time on the PC; the budget strip shows the same pause in training time
  (identical on a real PC; different in the demo because of the time-lapse).

## 4. Reading the training log

![Training log tab: the last lines of chouf's training output, with a filter field, Follow the end and Refresh](figures/fleet/05-log.png)

*Figure 7. The **Training log** tab shows the last 200 lines the training printed, refreshed every 5 seconds while the
tab is open. "Follow the end" keeps the newest line in view; the filter keeps only lines containing a word (try
`WARNING`, `eval` or `stage`). Warnings are amber, errors and tracebacks red. During a pause the log simply stops
growing: the processes are suspended. Reading the log is a quiet request for the hub: it is not printed in the hub's
window and does not fill the PC's command history (D252).*

## 5. Stopping a run

![The Stop dialog: a hazard band on top, IRREVERSIBLE, what stopping means, and a field where the PC's name must be typed before Stop training is enabled](figures/fleet/06-stop-dialog.png)

*Figure 8. Stop is the one command that cannot be undone, so the dialog carries the hazard band and asks for the PC's
name. The **Stop training** button stays disabled until the name matches exactly; <kbd>Esc</kbd> or Cancel closes it.*

What a stop does: SENTRY sends the training an interrupt (Ctrl+Break on Windows), waits up to 60 seconds
(`sentry.stop_grace_s`), then ends the whole process tree. The run folder and its checkpoints stay; COMMANDER has no
resume, so a new run starts from zero. After a remote stop, `train.ps1` does not build its results zip: run
`collect.cmd` on that PC. A PC can refuse remote stops altogether (remove `stop` from `sentry.allowed_commands` in its
`configs/fleet.yaml`); LOOKOUT then says "This PC does not accept a remote stop".

## 6. Light theme and the phone view

![LOOKOUT in the light theme: the parchment of a printed incident map, char text and a char Pause training button with yellow text](figures/fleet/07-light.png)

*Figure 9. Light theme, the viewer's parchment (top-right switch: follow the system, dark, light; remembered in this
browser, and "system" follows the operating system live). Yellow text would not be readable on parchment, so the main
button becomes char with yellow text, and selected text turns a dark Nomex.*

<img src="figures/fleet/08-mobile.png" alt="LOOKOUT at phone width: top bar on three lines, the fleet panel, then the selected PC with its commands and status cards stacked" width="300">

*Figure 10. At phone width the page becomes one column: the fleet, then the selected PC. LOOKOUT only listens on the
admin PC itself (127.0.0.1), so a phone sees it only through that PC (for example by remote desktop); this layout
also serves a narrow window beside the training log.*

## 7. When something looks wrong

| You see | It means | Do |
|---|---|---|
| Top bar: red dot, "Hub not answering, retrying", and a red banner with a hazard band | The page lost WATCHTOWER (or received a snapshot it cannot read) | Is the hub window still open? The page reconnects by itself |
| A PC row says **No heartbeat** (red), and a notice with a hazard band | No message from the PC for 20 s | Network or sleeping PC. SENTRY reconnects within 30 s; the numbers shown are its last report |
| A PC row says **Disconnected** (red) | The connection closed | SENTRY's window was closed, the PC restarted, or the hub restarted |
| **Crashed** (red) and a notice with a hazard band | The training stopped with an error | Open the Training log: the traceback is at the end |
| **Exited with code N** | The training ended by itself with an error code | Training log, then `logs/` in the run folder |
| A grey **waiting** toast | The command reached the PC but no answer came within 5 s | Watch the PC's state for a few seconds; send it again only if nothing changed |
| A PC never appears | Wrong address, firewall, or a different token | SENTRY's terminal says which: "not reachable" (address or firewall) or "refused: the hub does not know the fleet token" (copy `.fleet-token` again) |
| "The budget clock will be told as soon as the run folder exists" | Paused during the first seconds, before COMMANDER created its run folder | Nothing: SENTRY writes the pause into the folder as soon as it exists |
| Pause / Resume greyed out | The command does not fit the state, the PC is not online, or a command to it is on its way | Wait for the PC to come back online, or for the answer |
| "—" where a time should be | The number is unknown (for example no stop at the budget, or zero speed) | Nothing; it appears with the next progress record |

## 8. Rehearsing the demo

```
uv run --no-sync python scripts/fleet_demo.py        then open http://127.0.0.1:8791
```

Three fake training PCs appear: `chouf` (30 h into its run), `barouk` (26.5 h) and `qadisha` (12 h, slower than the
plan, so it shows the warning of Figure 4). A good five-minute story for the presentation:

1. Figure 3: the fleet at a glance; select `chouf`; read the cards, the strip, and the evaluation next to the rule.
2. Select `qadisha` (Figure 4): the early warning that the plan does not fit.
3. Pause `qadisha` (Figure 5): the clock stops; open its log and show that it stopped printing.
4. Resume (Figure 6): the toast; explain why the 72 hours are not shortened.
5. Open Stop (Figure 8) and cancel: why it asks for the name.

## 9. Where things are

| Need | Look at |
|---|---|
| How it works inside, the handshake, the costs | [how-fleet-works.md](how-fleet-works.md) |
| How LOOKOUT is built (architecture, data flow, every file) | [LOOKOUT technical reference](system/components/lookout/TECHNICAL.md) |
| Each component, plain and technical | `docs/system/components/{sentry,watchtower,lookout,signal}/` |
| Every number (ports, heartbeat, grace time, pause file) | `configs/fleet.yaml`, `configs/training.yaml` `budget`, [assumptions](knowledge/assumptions.md) |
| Decisions | `PROJECT.md` §16 D228 (FLEETWATCH), D229 (pause = pause the budget), D252 (LOOKOUT look + logic fixes) |
| Skills | `/fleet-ops` (operating), `/fleet-dev` (changing the code) |
| Refreshing these screenshots | start the demo, open LOOKOUT at 1440 × 900, follow §8, save into `docs/figures/fleet/` (replace real addresses by example ones) |

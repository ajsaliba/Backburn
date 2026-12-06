# End to end — how all components work together, from start to finish

> **Audience:** everyone. Plain words first; the details are in the tables under each diagram.
> This is the top-level view. Next level down: [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md) (communication costs, deployment)
> and [the plain overview](README.md). Each component: `components/<id>/README.md` (plain) and `TECHNICAL.md` (engineers).
> Checked against `perf/system-design-pass` on 2026-11-11; stage 3 updated 2026-11-12 (D168: training code removed)
> and 2026-11-17 (D207: COMMANDER built: behaviour cloning + MaskablePPO).

## 1. The whole journey on one page

The project runs through six stages. Each one uses some components and hands a **product** (a file or a trained model)
to the next stage. The first stage runs once; the middle stages repeat many times; the last one produces the demo and the
report.

```mermaid
flowchart TB
  subgraph S0["Stage 0 · Prepare the world (once, offline)"]
    direction LR
    ATLAS["ATLAS<br/>build the maps"]
    ALMANAC["ALMANAC<br/>write down every number"]
    PACT["PACT<br/>agree on the data shapes"]
    VERDICT0["VERDICT<br/>freeze the exam fires"]
  end
  subgraph S1["Stage 1 · Change and check (every pull request)"]
    direction LR
    HANGAR["HANGAR<br/>tests, rules, containers"]
  end
  subgraph S2["Stage 2 · One practice fire (the inner loop, millions of times)"]
    direction LR
    ARENA["ARENA<br/>run the episode"]
    EMBER["EMBER<br/>move the fire"]
    VANGUARD["VANGUARD<br/>move the units"]
    WAYFINDER["WAYFINDER<br/>find routes"]
    AFTERBURNER["AFTERBURNER<br/>speed up loops"]
  end
  subgraph S3["Stage 3 · Train the commander"]
    direction LR
    COMMANDER["COMMANDER<br/>learn (slot ready, code after the freeze)"]
  end
  subgraph S4["Stage 4 · Judge"]
    direction LR
    VERDICT["VERDICT<br/>run the exams"]
    DOCTRINE["DOCTRINE<br/>rule baselines"]
    LOGBOOK["LOGBOOK<br/>keep every result"]
  end
  subgraph S5["Stage 5 · Show and report"]
    direction LR
    CHRONICLE["CHRONICLE<br/>record episodes"]
    BEACON["BEACON<br/>stream live"]
    PANORAMA["PANORAMA<br/>3D viewer"]
    SHOWCASE["SHOWCASE<br/>website"]
  end
  REPORT[["Final report + defence"]]

  S0 -->|"tiles, configs, contract, frozen exam fires"| S2
  S1 -.->|"green checks keep main working"| S2
  S2 -->|"pictures + scores"| S3
  S3 -->|"orders"| S2
  S3 -->|"trained model (checkpoint)"| S4
  S2 -->|"exam episodes"| S4
  S4 -->|"tables with confidence intervals"| REPORT
  S2 -->|"recorded episodes"| S5
  S5 -->|"demo, figures, website"| REPORT
```
Read it top to bottom: prepare once, then loop between stage 2 (practice fires) and stage 3 (learning), then judge,
show and report. HANGAR watches every change throughout.

## 2. What each stage hands to the next

| Hand-off | Product | Format / place | Made by | Used by | Guard |
|---|---|---|---|---|---|
| 0 → 2 | map tiles + road caches | `data/maps/<tile>/static.npz + meta.json`, `data/roads/<tile>.json.gz` (65 tiles, in git) | ATLAS | ARENA (per-process tile cache) | split in `configs/tiles.yaml`; test tiles refused for training |
| 0 → 2 | every number | `configs/*.yaml` + `config_hash` | ALMANAC | EMBER, VANGUARD, WAYFINDER, ARENA | §16 row per change; hash in every result |
| 0 → all | data shapes | `src/contract.py` (contract v2) | PACT | ARENA, COMMANDER, DOCTRINE, CHRONICLE, PANORAMA | `check_contract_sync.py`, `/contract-change` |
| 0 → 4 | frozen exam fires | `configs/val_set.yaml`, `configs/test_set.yaml` (60 + 60, tag `test-set-v1`) | VERDICT (`make_scenario_set.py`) | VERDICT | guard hook + CI rule 1 |
| 2 ↔ 3 | picture + score / orders | observation `{grid, vec}`, reward, terminated / truncated, info / `int[26]` actions, `action_masks()` | ARENA | COMMANDER | masks from ARENA; the training component counts masked actions (acceptance row) |
| 3 → 4 | trained model | `experiments/<run>/model.zip` (MaskablePPO) | COMMANDER | VERDICT, through one `LOADERS` line (`src/policies.py`) | run folder with config, seed, commit (LOGBOOK, CI rule 3) |
| 4 → report | results | `experiments/<stamp>_eval_<set>/` CSV, summary, plot | VERDICT + LOGBOOK | report (`docs/REPORT_NOTES.md`) | baselines always next to the RL result (rule 2) |
| 2 → 5 | recordings | `web/public/data/runs/<id>.json.gz`, `maps/<map>.json`, `runs/index.json` | CHRONICLE | PANORAMA, SHOWCASE (`/simulator/`) | `check_episode.py` (CI integration) |
| 2 → 5 | live frames | Server-Sent Events, same frame format | BEACON | PANORAMA | same episode format v2 |
| 3 → 5 | brain trace (D241) | `web/public/data/brain/<run>.json.gz` + `brain/index.json` | COMMANDER (`train_commander.py --explain`) | PANORAMA (Brain mode) | every order = `model.predict`; the viewer checks it against the episode's decision log |

```mermaid
flowchart LR
  R["satellite rasters + OSM"] -->|ATLAS| T["tiles + roads (data/)"]
  T -->|ARENA| E["practice episodes (in memory)"]
  E -->|"COMMANDER"| C["trained model (checkpoint)"]
  C -->|VERDICT| V["evaluation CSV + CI (experiments/)"]
  T -->|ARENA + CHRONICLE| F["episode files (web/public/data)"]
  F -->|PANORAMA| D["3D replay"]
  V --> REP["report tables + figures"]
  D --> REP
```
The lineage of the main products: every number in the report traces back to a tile, a config hash and a commit.

## 3. Stage by stage

### Stage 0 · Prepare the world (once)
```mermaid
sequenceDiagram
  participant Dev as Student
  participant AT as ATLAS
  participant AL as ALMANAC
  participant VE as VERDICT
  participant Git as repository
  Dev->>AT: build_tile_bank.py --build, roads fetch (needs --extra gis, network)
  AT->>Git: data/maps (65 tiles), data/roads (65 caches)
  Dev->>AL: write configs/*.yaml (numbers + 🔴/🟡 sources)
  Dev->>VE: make_scenario_set.py --set val / test
  VE->>Git: val_set.yaml, test_set.yaml (frozen, tag test-set-v1)
```
After this, anyone can `git pull` and run everything offline. PACT (the contract) was agreed by both students on
2026-10-13 (v1) and 2026-10-22 (v2).

### Stage 1 · Change and check (every pull request)
HANGAR runs on GitHub: lint, contract sync, the full test suite, the team rules (frozen sets untouched, contract changes
logged, run folders complete), then records a fresh episode with CHRONICLE, checks it, builds PANORAMA and plays it in a
headless browser, and builds the container images. A change joins `main` only when all are green.

### Stage 2 · One practice fire (the inner loop)
```mermaid
sequenceDiagram
  participant P as policy (COMMANDER or DOCTRINE)
  participant A as ARENA
  participant AT as ATLAS (tile cache)
  participant W as WAYFINDER
  participant U as VANGUARD
  participant F as EMBER (+ AFTERBURNER)
  participant C as CHRONICLE (if recording)
  A->>AT: reset: pick a training tile, crop a 5.76 km window, vary it
  A->>W: build terrain, walking and road graphs (empty route memos)
  A->>U: place helicopters, engines, hand crews, drones at their bases
  A->>F: build the fire grid, light the ignition
  loop every decision (5 sim-minutes), up to 72 times
    A-->>P: picture (14 layers + numbers) and allowed orders
    P->>A: one (sector, task) per unit
    loop 5 sim-minutes
      A->>U: act for 1 minute
      U->>W: routes (from memory when asked before)
      U->>F: water, cut lines
      A->>F: spread 1 minute
      A->>C: frame
    end
    A->>A: threat map, score (losses, crews caught, flight time)
  end
  A-->>P: end: fire out, escaped, or 6 h limit
```
This loop is where almost all computer time goes (see SYSTEM_DESIGN §7).

### Stage 3 · Train the commander
```mermaid
stateDiagram-v2
  [*] --> Configured: LOGBOOK creates experiments/<run>/ (config, seed, commit)
  Configured --> WorkersUp: COMMANDER starts N worker processes (stage 2 inside each)
  WorkersUp --> Cloning: behaviour cloning from the teacher rule (first stage only)
  Cloning --> Collecting
  Collecting --> Learning: enough decisions collected
  Learning --> Collecting: update the network on the GPU
  Learning --> Checkpoint: every save interval / end of budget
  Checkpoint --> Collecting: continue
  Checkpoint --> NextStage: stage budget reached (fresh workers, next curriculum overrides)
  NextStage --> Collecting
  Checkpoint --> [*]: last stage done: model.zip + training_check.json
```
COMMANDER (D207, `scripts/train_commander.py`): behaviour cloning from `nearest`, then MaskablePPO through the
`calm` → `windy` → `full` stages of `configs/training.yaml`, on the env's own reward. Details:
[how training works](../how-training-works.md).

**Watching the run from the admin PCs (FLEETWATCH, D228).** On each training PC the run is started through SENTRY (`sentry.cmd -Hub <admin IP> -Seed N`), which reads COMMANDER's `logs/train.jsonl` and reports to WATCHTOWER on every admin PC, over SIGNAL's signed connection. The admins follow every run in LOOKOUT and can pause, resume or stop it. Nothing of the training changes: SENTRY supervises the process from outside. Details: [how FLEETWATCH works](../how-fleet-works.md).

### Stage 4 · Judge
```mermaid
sequenceDiagram
  participant VE as VERDICT
  participant LB as LOGBOOK
  participant A as ARENA (split = val, or test with --final)
  participant D as DOCTRINE
  participant C as COMMANDER checkpoint
  VE->>LB: new run folder
  loop each of 60 frozen fires
    VE->>A: reset(spec) — identical for every policy
    VE->>D: do_nothing, random, nearest, line_ahead play it
    VE->>C: the trained policy plays it
  end
  VE->>LB: per-fire CSV, means ± 95 % CI, paired differences, plot
```
The validation set is used during development; the test set runs once, for the final report.

### Stage 5 · Show and report
CHRONICLE records the demo episodes (`make_sample_episode.py`) into `web/public/data/`; PANORAMA replays them (for a
trained-commander episode, Brain mode adds COMMANDER's brain trace: how the network chose every order, D241); BEACON
streams a live run for the defence; SHOWCASE publishes the page with the viewer at `/simulator/`; HANGAR builds the
viewer and site images and deploys the site. The report takes VERDICT's tables and PANORAMA's figures.

## 4. Which component works in which stage

| Component | 0 Prepare | 1 Check | 2 Practice fire | 3 Train | 4 Judge | 5 Show |
|---|---|---|---|---|---|---|
| ATLAS | builds tiles | tests | window + variation | (inside 2) | exam windows | map files |
| ALMANAC | numbers | rules on changes | read at env start | same config in every worker | same config, hash in results | hash in headers |
| PACT | agreed | sync check | obs / action shapes | network sizes | policy interface | episode format |
| EMBER | | tests | fire spread | (inside 2) | (inside 2) | (inside 2) |
| AFTERBURNER | | identity checks | fast loops | (inside 2) | (inside 2) | |
| VANGUARD | | tests, unit audit | unit scripts | (inside 2) | (inside 2) | recorded paths |
| WAYFINDER | | tests | routes + memo | (inside 2) | (inside 2) | |
| ARENA | | tests | runs the episode | N copies | exam episodes | recorded / live episodes |
| CHRONICLE | | records + checks an episode | optional | off | optional samples | demo files |
| COMMANDER | | `test_agents.py` toy pipeline | gives orders | learns (BC + PPO) | evaluated policy | live policy (later) |
| DOCTRINE | | tests | gives orders | teacher (warm start, planned) | baselines | live demo policy |
| VERDICT | freezes exam fires | frozen-set rule | | | runs the exams | |
| LOGBOOK | | run-folder rule | | run folder | results folder | |
| BEACON | | tests | | | | live stream |
| PANORAMA | | build + headless play | | | | 3D replay |
| SHOWCASE | | site CI + preview | | | | website |
| HANGAR | | all checks | | | weekly health run | images, deploy, releases |
| SIGNAL | | `test_fleet_signal.py` | | handshake + sealed messages | | |
| SENTRY | | `test_fleet_sentry.py` (Ubuntu + Windows) | | runs + reports each training PC | | |
| WATCHTOWER | | `test_fleet_watchtower.py`, demo smoke | | the admins' hub | | |
| LOOKOUT | | `npm test` + build | | the admins' page | | |

## 5. On the calendar

```mermaid
gantt
  title Stages on the project calendar (2026)
  dateFormat YYYY-MM-DD
  axisFormat %b %d
  section Prepare
  Tiles, contract v1/v2, frozen sets   :done, s0, 2026-10-05, 2026-10-25
  section Build and check
  Simulator, units, viewer, CI          :done, s1, 2026-10-10, 2026-11-15
  section Train
  PPO training (after the sim freeze)   :s3, 2026-11-15, 2026-11-22
  section Judge
  Validation, then test set once        :s4, 2026-11-20, 2026-11-26
  section Show and report
  Demo, report, rehearsal               :s5, 2026-11-23, 2026-11-29
```
Bar start dates of the finished stages are approximate. Fixed dates: contract v1 2026-10-13, v2 2026-10-22, sim freeze
moved to ~Nov 14–15 (`START_HERE.md`), build done Sun 2026-11-22, then 23–29 November for debug, verify, report and
rehearse (`CLAUDE.md`).

## 6. Keeping this page true
When a stage gains or loses a component, or a hand-off product changes (new file, new format, new process), update this
page with `/system-design`; `scripts/check_component_docs.py` checks that it names every registered component.

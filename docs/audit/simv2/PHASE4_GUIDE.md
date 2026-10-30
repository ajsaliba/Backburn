# Phase 4 guide: realistic units

**Written:** 2026-10-25 · **Updated 2026-10-30 (team, D103–D106):** fleet fixed 3 helicopters · 4 engines (crew on foot) · 3 drones; interception a must; drones follow the fire front; escape = terminated + penalty; 4e–4h minimum, freeze Nov 1–2 (max Nov 6). **Updated 2026-10-29 (team):** simulation owner **Charbel** (Python), viewer owner **Antonios** (`web/`) · **Freeze:** **Nov 6 (hard)**
**Read first:** `CLAUDE.md`, `PROJECT.md` §5 (env), §16 (decisions), `docs/audit/SIMV2_BRIEF.md`,
`docs/audit/simv2/ACCEPTANCE.md`, `docs/how-units-work.md`, `configs/units.yaml`, `src/units/`.

This is a **goal and checklist document**, not an implementation recipe. You and your assistant choose the
design; this file says what the result must achieve, what must not break, and how we check it.

---

## 1. Why this phase matters
Today the units are scripts that work but are not realistic enough to defend:
- trucks drive through forest (no roads),
- dip sites and bases sit at random distances,
- a repeated order restarts the job instead of continuing it,
- units go where the fire **is**, not where it **will be**,
- status labels are wrong (refuelling shows REFILLING, a caught crew shows GROUNDED),
- the fleet is fixed at 2 helicopters · 2 crews · 2 drones (drones disabled).

After Phase 4, a firefighter should look at an episode and say "yes, that is how we would move".

## 2. Hard rules (do not break)
1. **D59: all unit behaviour lives in Python (`src/units/`, `src/env/`).** The web viewer only *displays* what Python records (Unreal is frozen, D98); it draws Python's paths, no routing of its own.
   No unit logic in C++.
2. **Units are scripts. Only the commander (PPO) learns.** No learning inside units.
3. **Physics is frozen for this phase.** Don't change `src/fire/` behaviour. Run `scripts/acceptance.py`; the physics rows must
   stay PASS / ACCEPTED EXCEPTION.
4. **Contract v2:** Phase 4 is the last contract change before the freeze. Use the `/contract-change` skill; update
   `src/contract.py` and the docs together; log it in `PROJECT.md` §16.
5. **Every new number** goes in `configs/units.yaml` (never hard-coded) with a row in `docs/knowledge/assumptions.md`:
   value, unit, **source**, or 🔴 if it is our assumption.
6. **No silent decisions:** every design choice gets a §16 row (`proposed`) + detail in `implementation-decisions.md`.
7. **Work on a branch** (`feat/simv2-phase4`) off fresh `main`; PR into `main` (**merges into main only through PRs**, team 2026-10-29); merge commit, not squash.
8. **Never touch the frozen test/val scenario files** (regenerated only at the freeze, Phase 6).
9. Keep the env fast enough: acceptance speed rows at W 192 (1 env ≥ 30 dec/s, PPO ≥ 75 dec/s) must still PASS.

## 3. What the phase must achieve (the checklist)

### 3.1 Real geography for logistics (light Phase 3, needed by the units)
- [ ] **Roads/tracks** from OpenStreetMap for Lebanon attached to the 384² tiles (road class → speed). Attribution (ODbL) in README.
- [ ] **Real helicopter bases** (Lebanese Air Force bases that operate helicopters), with cited sources.
- [ ] **Real dip sites:** sea coast, Qaraoun, Chabrouh and other lakes/reservoirs big enough for a bucket.
- [ ] **Crew water refill points:** road-connected village points / hydrants (🔴 assumption, documented).
- [ ] Report per tile: distance to nearest dip site, to nearest base, % of the window reachable by road within 30 min.
- [ ] Download size known before downloading (> 1 GB → ask).

### 3.2 Fleet and unit types
- [x] Max fleet: **3 helicopters · 4 engines · 3 hand crews · 3 drones** (team 2026-10-29, D99) → 13 slots (D102, 4c).
- **Fleet fixed 2026-10-30 (D103):** 3 helicopters · 4 engines · 3 drones. Each truck carries its crew, who walk out on
  foot to cut lines; the truck stays on roads. Hand-crew slots stay in the contract, always masked as absent.
- [ ] Ground units split into two types (4 engines + 3 hand crews):
  - **Engines (trucks):** drive only on roads/tracks; park at the nearest reachable point; pump water; hose lay from the truck.
  - **Hand crews:** arrive by road, then walk in; cut firelines / clear vegetation; no big water tank.
- [x] ~~**Training:** fleet sampled per episode~~ → built in 4c (off by default), not used: fixed fleet (D103).
- [ ] **Hand-picked fleet:** a scenario field + a CLI option on every script that runs episodes (later used by the live demo).

### 3.3 Realistic travel and work (every number sourced or 🔴)
- [ ] **Helicopters:** cruise speed, take-off/climb, dip time, drop, fuel endurance and refuel at base, night grounding.
- [ ] **Engines:** route on the road network (fire-blocked road → re-route; no route → nearest parking + walk/hose),
      hose reach, pump rate, tank size, refill trips.
- [ ] **Hand crews:** walking speed by slope (e.g. Tobler's hiking function), fireline cutting rate by fuel type,
      safety retreat rule (keep the existing one or improve it).
- [ ] No ground unit ever moves through cells it cannot physically cross (test it).

### 3.4 Orders, intercept and statuses
- [ ] **Orders persist:** repeating an order continues the current job; a new order re-plans.
- [ ] **Intercept (MUST for helicopters + engines, D106):** units aim where the fire **will be** when they arrive (use the threat/arrival map),
      re-targeting every minute inside the ordered sector; events (path blocked, tank empty, cell burned) trigger a re-plan.
- [ ] **Statuses:** correct REFUELING and CAUGHT; add WAITING; add others only if needed (document why).

### 3.5 Drones
- [x] Decided 2026-10-30 (D106): **visible scouts** that follow the fire front inside their assigned sector (prefer the
      head), battery swaps; no interception; no change to what the agent observes.

### 3.6 Decision log + episode format v2 (needed for the web viewer)
- [ ] Per unit, per decision: order, status, target cell, short reason code ("intercept", "refuel", "retreat: fire 2 cells").
      In `info` and in the episode file.
- [ ] **Episode format v2** documented in `PROJECT.md` §10.2: everything the web viewer needs to replay (unit type, position,
      status, target, path, water, decision log, fire cell changes). This is the single interface Python → viewer.

### 3.7 Realism review
- [ ] A table of **every** parameter in `configs/units.yaml`: value, unit, source, keep/change. Compare with what Lebanese
      Civil Defense / army helicopters actually use where possible.

## 4. Suggested order (adapt if you have a better one)
1. **Design doc first** (`docs/audit/simv2/phase4_design.md`): choices for 3.1–3.7, numbers with sources, contract changes,
   tests, effort per item, what to cut if late. **Charbel reviews it before any code.**
2. Real map data (roads, bases, dip sites) attached to tiles.
3. Unit types + fleet slots + masks (contract v2 changes).
4. Movement: helicopters → engines on roads → hand crews walking + cutting lines.
5. Orders persist + intercept + statuses.
6. Drones (as decided).
7. Decision log + episode format v2.
8. Realism review, tests, acceptance re-run, docs, report.

**Stop and report after each step**, so Charbel can check it (and so mistakes stay small).

## 5. How we check it (acceptance for Phase 4)
| Check | Pass when |
|---|---|
| Trucks stay on roads | 0 truck positions off the road network (except the allowed parking/off-road rule) over all val episodes |
| Crews walk realistically | walking speed matches the slope rule; 0 crossings of impassable cells |
| Helicopter cycle | uses the real dip distance; refuel at base shows REFUELING |
| Orders persist | a repeated LINE order → the line keeps growing, no re-plan |
| Intercept | target arrival margin ≥ ETA + setup time |
| Statuses | full helicopter cycle and caught crew show the right labels |
| Fleet | shapes/masks correct for every fleet size, incl. hand-picked |
| Decision log | an entry for every unit at every decision |
| Safety | crews caught ≤ 1 per 200 crew-episodes |
| Physics untouched | acceptance physics rows unchanged |
| Speed | acceptance speed rows still PASS at W 192 |
| Tests | full suite 0 failed |
| Baselines | do-nothing / random / nearest-flames re-measured on val with the new units (escape %, value lost) |

Also make **top-down images** (like `scripts/figure_phase1b.py`) of 3 val fires showing unit paths, so we can see the
behaviour, not just numbers.

## 6. What to report after each step (keep this shape)
1. Done · 2. Numbers (before → after, date + machine) · 3. Tests · 4. Images · 5. Problems found · 6. **Decisions for the team**
(options + recommendation) · 7. Schedule vs the freeze · 8. Docs updated / already correct (one line each) · 9. Git (branch, commits).

## 7. Docs to keep in sync (every step)
`STATUS.md`, `WORKLOG.md`, `JOURNAL.md`, `REPORT_NOTES.md`, `PROJECT.md` (§5, §10.2, §16), `assumptions.md`,
`implementation-decisions.md`, `how-units-work.md`, `how-env-works.md`, `ARCHITECTURE.md`, `USER_GUIDE.md`, `README.md`.

## 8. Out of scope for Phase 4
Learning/PPO changes · reward numbers (Phase 5) · escape rule and weather mix (Phase 5: D104 escape = terminated + penalty + several border cells ≥ 10 min; D105 average spring/summer/fall day, medium difficulty, loophole tests) · sensors / partial observability (Phase 4b)
· dozers and backburning (later, only if time) · viewer code (Antonios, reads episode format v2) · Unreal (frozen).

## 9. Still open on Antonios's side (course-critical, don't drop)
Baselines 4–5 (head-fire first, protect assets first) and the abstract MDP + value iteration + tabular Q-learning.
If Phase 4 takes all your time, tell Charbel today so he can take these instead.

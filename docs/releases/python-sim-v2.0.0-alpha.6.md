# Python simulator v2.0.0-alpha.6: Batch 1 gate fixes, baseline 4, named components and a locked architecture

**Tag:** `python-sim-v2.0.0-alpha.6` on 7949528 (`main`, after #51–#55) · **Date:** 2026-11-12 · **Track:** Python simulator ·
**`sim_version`:** 1 (not bumped, see v3.0.0) · **`config_hash`:** `5cda821d00f6` (W 192) ·
**Tagged:** 2026-11-25, after the fact (D227). The commit and its tests are from 2026-11-12.

The unit doctrine was fixed step by step against a controllability gate. The fourth baseline was added. The code was
then reorganised into 17 named components, and their interfaces were locked. The two refactor PRs leave the
simulator's behaviour unchanged. The doctrine fixes change the results.

## Changes since v2.0.0-alpha.5
**Batch 1, Steps 3–5 (#51, Charbel + Claude)**
- **Baseline 4 `line_ahead` (D146).** Hand crews cut a line ahead of the head, engines attack the flanks, helicopters
  drop on the head and drones scout. The evaluation harness gets a `contained` metric and `--workers`.
- **Controllability gate (D147).** Control tests plus `scripts/controllability_gate.py`. The 30 *medium* val fires are
  chosen with do-nothing only. First result: line_ahead contains 13 % of them → **STOP, too hard**.
- **Gate fixes G1–G5:**
  - **G1 (D148):** line rate = NWCG per-person rate × crew size (engine 5, hand crew 8).
  - **G2 (D149):** an anchored LINE follows a fire isochrone and ties into burned ground.
  - **G3 (D150):** engine crews work indirectly (wet line, else cut line beside the road) when direct attack is barred.
  - **G4 (D151):** crew safety, with a station alarm, an ember zone, a walk-back retreat and a 90 m ignition-free zone
    round the stations.
  - **G5 (D152):** a sturdier escape rule (the fire must hold the window border).
- **Option (f), team 2026-11-10/11:**
  - **D153:** a strong-wind stand-down doctrine.
  - **D154:** units no longer walk back and forth on foot.
  - **D155:** the training sampler checks the road path.
  - **D156:** diagnostics for the report.
- `docs/BACKLOG.md` (must / can / later).

**Architecture (#52–#55, Antonios + Claude)**
- **Unreal Engine removed (D157).** The Unreal bridge (`src/ue_bridge/`), its scripts and tests are gone. Python was
  already the only simulator (D59).
- **Behaviour-neutral speed and structure (D158–D167):**
  - **D158:** WAYFINDER's exact route memo (−6 to −9 % per decision, identical results).
  - **D160, D162:** 17 named components, each with one responsibility and two docs (`docs/system/`).
  - **D163:** a pluggable unit registry.
  - **D164:** one policy interface (`src/policies.py`).
  - **D165:** a dependency rule checked by a test.
  - **D166:** logistics placement moved out of the env.
  - **D167:** cleanup.
  - **Check:** the masks, actions, observations, rewards and info of 9 recorded episodes are byte-identical before and
    after.
- **One fire per map (D161, supersedes D121).**
- **Training code removed, slot kept (D168).** RELAY (D159) and the PPO smoke test are deleted; the code stays in
  `ef67fee`. COMMANDER is a planned component.
- **Architecture lock (D169).**
  - `docs/system/architecture.lock.json` holds every component's public interface and its imports from other
    components.
  - `scripts/check_architecture.py` compares the code with it.
  - CI runs one GitHub check per component plus one for the whole system.
  - A change to the registry or the lock needs a §16 decision and the human-applied PR label `architecture-change`.

## Numbers
- Tests: 430 passed, 3 xfailed (2026-11-12, i7-13650HX laptop, Windows 11, PR #54).
- Gate (medium val fires, fleet 3·4·3·3): line_ahead contained 13 % before G1. After G1–G5 the gate still did not pass,
  and the team chose option (f) (`docs/audit/simv3/batch1_report_2026-11-12.md` §11–§18).

## Known limits
- The controllability gate is not passed: the rules contain too few medium fires. This is reported, not hidden (rule 5).
- There is no training code in this version (D168).

**Compare:** [`python-sim-v2.0.0-alpha.5...python-sim-v2.0.0-alpha.6`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/python-sim-v2.0.0-alpha.5...python-sim-v2.0.0-alpha.6)

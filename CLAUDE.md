# CLAUDE.md — Backburn

You are helping the maintainers of Backburn, an open-source project (AGPL-3.0, D249) on GitHub at
https://github.com/ajsaliba/Backburn. Every line must stay explainable to a new contributor.
Teach as you build: explain *why*, keep code simple and readable, no clever tricks.

## The project in one line
An RL **commander** learns to send helicopters, engine crews and drones to contain a simulated
wildfire on real Lebanese terrain, and is tested against dispatch rules and an optimization
baseline on maps, fires and winds it never trained on.

## Open source
Public since 2026-12-08 under the GNU AGPL-3.0 (`LICENSE`). Contributions follow `CONTRIBUTING.md`, conduct
`CODE_OF_CONDUCT.md`, vulnerability reports `SECURITY.md`. Write every text for an outside reader: no private context.

## Source of truth
- **Read `START_HERE.md` (repo root) first:** where the project stands, what to read, where to continue.
- `PROJECT.md` holds the full spec, plan and decisions. **Read only the section you need** (it is long):
  env/units/obs/action/reward/scenarios §5 · learning §6 · evaluation §7 · scope §8 · viewer §9 ·
  stack/API/episode file §10 · sync rules §11 · roles §12 · roadmap §13 · sanity tests §15 · decisions §16
- Code knowledge: `docs/knowledge/README.md` (module map) → `docs/how-<module>-works.md`.
  Every flagged number: `docs/knowledge/assumptions.md`.
- Versions (D227): three live tracks, each with tags and notes in `docs/releases/` (the index lists every version and
  the tag rules):
  - **project** `project-vX.Y.Z` = the whole repo (MAJOR = contract version), listed in `CHANGELOG.md`;
  - **Python simulator** `python-sim-v*`;
  - **web viewer** `web-viewer-v*`.

  Unreal is retired (`docs/releases/retired/`). Changes not released yet go in `docs/releases/UNRELEASED.md`.
  `README.md` is the short open-source landing page (laid out like the World Monitor README); `REPOSITORY.md` describes
  the current version, every command and every directory.
- Shared tracker (tasks + work log): https://claude.ai/artifact/AdnwnqpiFXV5EaT57Heu6G

## Roles
- **A — Engine & brain:** map pipeline, fire engine, unit scripts, Gymnasium env + recorder,
  threat map, map variation, PPO training.
- **B — Baselines, evaluation & app:** baselines 1–6, abstract MDP (value iteration, Q-learning),
  evaluation + ablations, FastAPI server, React/R3F 2.5D viewer.

## Contract v3 (2026-11-24, D221; v2 2026-10-22; v1 frozen 2026-10-13) — do not change without the team (`/contract-change`)
`CONTRACT_VERSION = 3` lives in `src/contract.py` and is mirrored in `web/src/contract.ts`, whose other values stay the
v1 window the viewer was built on; `scripts/check_contract_sync.py` compares them. **v3 changes only the reward terms**
(Phase 5, D216, `configs/reward.yaml scheme: phase5`): value lost (+ ½ of water-put-out cells) · village exposure ·
burning cell-minutes · helicopter flight minutes · crews caught · fire-out bonus · escape (−max(projected value in the
fire's path, 2 × value lost, 3 × burn-on value before 6 h, D225)); v2's terms below remain as `scheme: contract_v2`. Everything else below is unchanged.
- Cell 30 m · physics window W×W centred on the fire (W = `scenario.window.cells`, 128 or 192, multiple of 16) ·
  8×8 = 64 sectors of W/8 cells · units act on the full window
- Physics step 1 sim-minute · decision every 5 sim-minutes · episode ≤ 72 decisions (6 h)
- Cell states: UNBURNED, BURNING, BURNED, WET, FIREBREAK, NONFUEL
- Observation `grid` float32[14, W/2, W/2] (window pooled 2×2: burning/wet/threat/unit positions max, rest mean), channel order:
  0 burning · 1 burned · 2 wet (0–1 remaining) · 3 firebreak · 4 non-fuel · 5 spread potential ·
  6 elevation · 7 slope · 8 value map (log) · 9 threat map · 10 heli pos · 11 crew pos ·
  12 drone pos · 13 seen mask
- Observation `vec`: time sin/cos, night flag, minutes to dark, wind speed + dir sin/cos,
  noisy 1 h forecast, moisture one-hot, then per unit slot: available, x, y, status one-hot,
  water, fuel/battery, current sector, current mode
- Action: MultiDiscrete, per unit slot = (sector 0–63, mode)
  - helicopter modes: DROP, REFILL, HOLD · crew modes: LINE, ATTACK, REFILL, RETREAT · drone modes: SCAN, HOLD, RETURN
  - v1 fleet 2·2·2 → `[64,3, 64,3, 64,4, 64,4, 64,3, 64,3]`; impossible actions masked
  - v2 (D102): types heli · engine (= v1 crew) · handcrew (LINE, RETREAT, HOLD) · drone in 13 fixed slots 3·4·3·3 →
    `ACTION_NVEC` 26 dims; episode fleet from `--fleet` / set / `scenario.fleet_sampler` / `units.fleet` (3·4·3·3, D140);
    absent slots masked to sector 0 + no-op, zero status block (`src/env/fleet.py`)
- Reward per decision (terms frozen, numbers in `configs/reward.yaml`), all in **value units**, one divisor:
  `r = −(Σ value(newly burned) + C_crew·crews_caught + c_fly·heli_flight_min − B_out·fire_out) / V_norm`, γ = 0.99.
  Decided 2026-10-14 (`PROJECT.md` §5.6): V_norm 1,000 · C_crew 5,000 · c_fly 1/min · B_out 500.
  v2 adds `+ C_escape·escaped` (C_escape 10,000 placeholder). **Outcomes only.** 6 h limit → `truncated=True` (never
  `terminated`), so PPO bootstraps future losses; `terminated=True` when no cell is burning OR the fire ESCAPED (a burning
  window-border cell = initial attack failed, `info["escaped"]`).
- Value weights (config, Phase 5 D216): village 45 · cedar reserve 15 · farm 10 · forest 8 · shrub 2 · grass 1
  (tiles built with 100 · 50 · 20 · 1 · 0.5 · 0.3, `value_weights_built`; ATLAS re-derives the value layer at load).
  Villages are **burnable** (low-spread urban-interface fuel, D6); non-fuel = water, rock, road, bare.
- "Frozen" = shapes, channel order, slots, modes, reward terms, episode format. Numbers live in
  `configs/*.yaml`: tune freely, but log every change in `PROJECT.md` §16.
- `env.step` returns `obs, reward, terminated, truncated, info`
  (info: burned_ha, value_lost, water_used_L, flight_min, crew_min, fire_out, units)
- Episode file for the viewer: format in `PROJECT.md` §10.2 (positions in meters, sparse cell diffs)

## Hard rules
1. Never change the contract above without telling the humans to log it in `PROJECT.md` §16
   and bump `CONTRACT_VERSION` on both sides.
2. Never report an RL result without baselines next to it. Never train on the test tiles or
   touch the frozen test set (frozen once tiles are chosen: target Oct 16, latest Oct 25).
3. Every experiment saves: config YAML + seed + git commit hash → `experiments/<run_id>/`.
4. Flag every number that is an assumption (bucket size, speeds, tank, line rates...).
   Put it in a config file, never hard-coded in logic.
5. Be honest when RL isn't beating the rules. Small or negative results are reported, not hidden.
6. Units are **scripts**; only the commander learns. Don't add learning to units unless asked.
7. **No silent decisions.** Any choice you make while coding (new assumption, changed number, dropped
   library, changed behavior) gets a `proposed` row in `PROJECT.md` §16 in the same PR, plus detail in
   `docs/knowledge/implementation-decisions.md`. If code and `PROJECT.md` disagree, stop and ask.
8. Only the repo-root `PROJECT.md` / `CLAUDE.md` are real. Ignore any copy outside the repo.
9. **Docs follow every change** (`/docs-sync`). After any update, update every concerned Markdown file in the same PR,
   not only `README.md`: the `docs/how-*-works.md`, `USER_GUIDE`, `ARCHITECTURE`, `START_HERE`, `docs/knowledge/`,
   nested `CLAUDE.md` files, `site/README.md`, skills and the work log, plus screenshots and their captions.
10. **Code fits the architecture, never the reverse** (D169). Before changing code, load `/architecture-guard`: put the
   change in the component that owns the job, behind its existing interface (private `_names` are free). Public names,
   imports between components and `docs/system/components.yaml` are locked in `docs/system/architecture.lock.json`
   (`scripts/check_architecture.py`, one CI check per component). Never edit the registry or the lock, or apply the
   `architecture-change` label, to make a check pass: if the change cannot fit, stop and tell the humans
   (`/architecture-change` is their decision).
11. **History is append-only** (D227, `/project-history`). Never delete, move or rewrite:
   - tags or GitHub Releases;
   - `main`'s commits (no rebase, reset, amend or force push; undo with `git revert`);
   - released notes `docs/releases/<tag>.md`;
   - `docs/JOURNAL.md` and `docs/log/WORKLOG.md`;
   - `docs/audit/` and `experiments/` records;
   - old `PROJECT.md` §16 rows (only their status cell may change).

   Add on top instead: a new version, an `## Update YYYY-MM-DD` section, a new log line, a superseding §16 row. Every
   PR adds its change to `docs/releases/UNRELEASED.md`, and versions are cut with `/release-notes`. The guard hook and
   the PR check enforce this. A real correction needs the team and the human-applied label `history-correction`.

## Fixed numbers you must not re-invent
- Performance budget (`PROJECT.md` §15): fire only ≥ 1,000 physics steps/s · full env ≥ 50 decisions/s
  per process · training ≥ 300 decisions/s aggregate, measured with a short training run (was the PPO smoke test, team
  2026-10-22; removed with the training code, D168: COMMANDER measures it in `training_check.json`, D207). **At the chosen window W 192 (team 2026-10-24, D89): full env ≥ 30, PPO training ≥ 75 decisions/s**
  (training time accepted). Report every benchmark
  with date + machine. Any other budget number in nested docs is outdated.
- Fire physics: in-house Rothermel (1972), validated vs Anderson (1982), e.g. FM10 ≈ 7.9 ch/h at
  Anderson's reference conditions. No `pyretechnics` in the core path (D1, accepted).
- Crown-fire proxy (accepted, W3): conifer cell + very dry + 10-m wind ≥ 7 m/s → ROS = 3.34 × FM10 ROS
  (Rothermel 1991), 2× spotting. Thresholds in `configs/fire.yaml` (🔴).
- Test set: tile ids + seeds in a committed file, frozen as soon as tiles are chosen (target Oct 16).
  Never train or tune on it.

## Code map (where things are — don't explore, look here first)
| Path | What |
|---|---|
| `src/contract.py` | constants, enums, channel indices, action nvec, `CONTRACT_VERSION` |
| `src/config.py` | loads `configs/*.yaml` into one `SimConfig` |
| `src/fire/` | Rothermel table, moisture cycle, directional ROS field, `FireGrid` spread/spotting |
| `src/mapprep/` | real tiles (DEM + WorldCover; 384², central 256² identical to v1, D90), synthetic maps, map variation, `TileMap`; OSM roads with frame check + road layer (`roads.py`), real helibases / dip sites / roadside water points (`places.py`, D101) |
| `src/units/` | helicopter / engine (`engine.py`: truck on roads only + crew on foot, D119; v1 rules in `crew.py`) / hand crew (`handcrew.py`, D102) / drone scripts on a shared movement base; terrain + walk router (`pathing.py`), road graph (`roadgraph.py`, D101) + road driving (`roaddrive.py`); interception from the arrival map (D120) |
| `src/env/` | `WildfireEnv` (Gymnasium, 13 fixed unit slots), fleet per episode (`fleet.py`, D102), scenario sampling (one fire per map, D161; frozen two-fire specs replayed as stored), threat map (on the pooled grid, D88), obs, reward, recorder, logistics placement (`logistics.py`, D166), debug view |
| `src/accel.py` | optional Numba kernels (fire front, truck Dijkstra; D86), identical results, off with `WILDFIRE_NUMBA=0` (`scripts/check_accel.py`) |
| `src/agents/` | **COMMANDER (D207):** `network.py` SectorCNN · `bc.py` behaviour cloning · `train.py` BC → MaskablePPO curriculum (measured reward scale, val-v2 evals + health flags, D223) · `_bc_kl.py` KL penalty towards the BC policy (D226) · `_mdp.py` abstract MDP, value iteration + Q-learning (D224) · `_explain.py` brain trace for the viewer's Brain mode (`--explain`, D241) · `loader.py` (`LOADERS["ppo"]`, `LOADERS["mdp"]`, refuses models of another contract); entry `scripts/train_commander.py`, settings `configs/training.yaml`; explained in `docs/how-training-works.md` |
| `src/mapprep/catalog.py` | ATLAS tile catalogue (D162): `MAPS_DIR`, `load_tiles` (per-process cache), `load_tile`, `tile_split`, `refresh_fuel` |
| `src/env/recorder.py` | CHRONICLE (D162): all recording, `save_recording(env, out_dir, run_id)`, `map_file(env)`; the env only calls its hooks |
| `src/units/route_memo.py` | WAYFINDER exact route memo (D158), off with `WILDFIRE_ROUTE_CACHE=0` |
| `src/units/registry.py` | unit registry (D163): `UNIT_CLASSES`, `build_unit`; callers ask the unit (`allowed_modes`, `check_caught`, `revealed`, …), never `isinstance` |
| `src/policies.py` | policy interface + registry (D164): `@register`, `get_policy("nearest" \| "<loader>:<path>")`; `LOADERS` is empty until the training component adds its loader |
| `docs/system/EXTENDING.md` | **read before any structural change**: one place per kind of change, the dependency rule (`components.yaml` `depends_on`, `scripts/check_architecture.py`, D165), training design |
| `docs/system/architecture.lock.json` | **the locked architecture** (D169, generated, never hand-edited): each component's public interface + every name it imports from another component; checked by `scripts/check_architecture.py` (`--component <id>`), `.github/workflows/architecture.yml`, the hooks; changed only via `/architecture-change` |
| `src/baselines/simple.py` | do-nothing, random, nearest-flames (baselines 1–3) |
| `src/eval/` | `run_set.py` eval harness (frozen sets, CIs) · `realism.py` realism audit probes (`scripts/realism_audit.py`) |
| `docs/system/` | **named components** (D160): `components.yaml` registry (ATLAS … HANGAR → code paths), `END_TO_END.md` (all components from start to finish, six stages), `SYSTEM_DESIGN.md` (communication map, measured costs), `components/<id>/README.md` (plain) + `TECHNICAL.md` (engineers); checked by `scripts/check_component_docs.py` |
| `configs/` | `fire.yaml` `units.yaml` `scenario.yaml` `reward.yaml` `tiles.yaml` |
| `.github/` | GitHub Actions: CI, simulator↔viewer integration (`web/tests/ci/`), PR team rules (`scripts/ci_pr_checks.py`) + PR format (`scripts/ci_pr_format.py`, `pull_request_template.md`), weekly health, release notes (`docs/how-ci-works.md`) |
| `docker/` · `deploy/k8s/` · `compose.yaml` | **container images** (D113): `sim` / `viewer` / `site` Dockerfiles, kustomize base (GHCR images) + `overlays/local`; built, tested in kind and published to `ghcr.io/ajsaliba/backburn-*` by `containers.yml` (see `docs/how-containers-work.md`, skill `/containers`) |
| `docs/releases/` | one notes file per version tag (`python-sim-v*`, `web-viewer-v*`), `LATEST`, version rules; published as GitHub Releases by `release-notes.yml` |
| `scripts/` | benchmark, **acceptance table** (`acceptance.py`), unit audit (`audit_units.py`: off-road, stacking, speed caps, interception), sample episode + format check (`check_episode.py`), contract sync check, artifact inspector, realism audit |
| `web/` | Vite + React + TS + Tailwind + R3F viewer (see `web/CLAUDE.md`) |
| `site/` | **descriptive project website** (not a simulator): React + TS + Tailwind page (Vite) + Node/Express API; all text in `site/shared/content.ts`; API rules in `site/shared/api.ts` shared by Express and the Cloudflare Worker (`site/worker/`, `site/wrangler.jsonc`); CI `site.yml`, deploy `deploy-site.yml` (see `site/CLAUDE.md`, `docs/how-site-works.md`, D83, D84) |
| `src/fleet/` · `fleet-ui/` | **FLEETWATCH** (D228): SIGNAL (`signal.py`, handshake + signed messages) · SENTRY (`sentry/`, training-PC agent started by `deploy/training/sentry.*`) · WATCHTOWER (`watchtower/`, admin-PC hub, `deploy/fleet/`) · LOOKOUT (`fleet-ui/`, the admins' page); `configs/fleet.yaml`, `docs/how-fleet-works.md`, skills `/fleet-ops` `/fleet-dev` |

## Claude tooling in this repo (use it — it saves tokens)
- **Skills** (`.claude/skills/`, load on demand): `/session-ritual` `/env-dev` `/fire-physics` `/map-tiles`
  `/viewer-dev` `/experiment-run` `/contract-change` `/feature-branch` `/sanity-check` `/realism-audit`
  `/physics-acceptance` `/sim-release` `/site-dev` `/containers` `/docs-sync` (before every commit/PR: all concerned docs)
  `/system-design` (components, communication, measure-then-optimise) `/component-docs` (a component's plain + technical docs)
  **`/architecture-guard`** (before any code change: fit it into the locked architecture) `/architecture-change` (the
  governed path when the team decides the architecture must change, D169)
  **`/project-history`** (before touching tags, `main`, notes or logs: append-only, D227) `/release-notes` (cut a
  version on any track, notes + tag + tables) `/docs-audit` (whole-repo documentation check, before a release or weekly)
  `/fleet-ops` (watch / pause / stop the training PCs from an admin PC, D228) `/fleet-dev` (change FLEETWATCH)
  **`/review-wildfire-change`** (review lenses, self-review before a PR; also used by `claude-review.yml`)
  **`/verify-wildfire`** (prove a change in the running sim/viewer/site, PR screenshots) (D250)
  **`/deliver-pr`** (always, once a change is implemented and tested: commit, push, PR, wait for the checks, fix, notify; D266)
  **`/site-seo`** (after any change to the website's text: review the search tags, `npm run seo:accept`; D267)
  · vendored (D134, `.claude/skills/VENDORED.md`): viewer UI/motion `/impeccable` `/emil-design-eng` `/review-animations`
  `/animation-performance` `/improve-animations` `/choreograph` `/break-ui` `/pick-ui-library` `/animation-vocabulary`
  `/find-animation-opportunities` `/frontend-design`, viewer checks `/webapp-testing`, website only `/taste-skill`
- **Subagents** (`.claude/agents/`): `test-runner` (run tests, return only failures — use it instead of
  running pytest here) · `physics-reviewer` · `contract-guardian` · `module-explainer`
- **Hooks** (`.claude/settings.json`): session context on start · guard blocks reading rasters/.npz/
  episodes/node_modules (use `scripts/inspect_artifact.py`), blocks test-set edits, asks before contract
  edits and before any architecture change (registry, lock, `--write-lock`, the `architecture-change` label) · ruff +
  contract-sync + architecture check of the edited file's component after edits (silent when clean) · Stop/SubagentStop
  gate `architecture_gate.py`: Claude cannot end a turn while the working tree breaks the architecture; `seo_gate.py`: nor while the website's text
  changed without a review of its search tags (D267)
- Nested `CLAUDE.md` files in `src/fire/`, `src/units/`, `src/env/`, `web/`, `site/` load only when you work there.
- **Tool-neutral layer (D250, World Monitor's setup, `docs/how-tooling-works.md`):** `AGENTS.md` (rules for any agent,
  points here) · git hooks `.githooks/` (`make hooks`: unicode + ruff + merged-PR guard on commit; base guard +
  contract + architecture on push) · `make verify` · `docs/solutions/` (grep prior fixes first; add one when a fix was
  non-obvious) · `docs/security/threat-model.md` · workflows `lint.yml` `codeql.yml` `ci-health.yml`
  `contributor-trust.yml` `claude-review.yml` · actions pinned to commit SHAs (keep it so in new workflows)

## Code conventions
- Python 3.11 (`uv`) · NumPy first (Numba only if a benchmark proves it's needed) · type hints ·
  short functions with docstrings that say what and why.
- Gymnasium API; Stable-Baselines3 + sb3-contrib (MaskablePPO); PyTorch; TensorBoard.
- Configs in `configs/*.yaml`; no magic numbers in code.
- Tests with `pytest` in `tests/`; the simulator sanity tests are in `PROJECT.md` §15.
- Seeds: every random call goes through a seeded `np.random.Generator`.
- Large files (raw rasters, checkpoints) never go in git; keep them in `data/raw/` (gitignored)
  or release assets.
- Frontend: React + TypeScript + Tailwind (Vite), Three.js via React Three Fiber + drei.
  Keep per-frame sim data in refs / `useFrame`, not React state.
- Windows laptops (i7-13650HX, RTX 4050, 16 GB): install PyTorch **with CUDA**; scripts that
  use `SubprocVecEnv` need an `if __name__ == "__main__":` guard.
- Setup: `uv sync` (core) · `uv sync --extra gis` (map building) · `uv sync --extra rl` (training) · `--extra speed` (Numba).
  Usually all together: `uv sync --extra rl --extra gis --extra speed`.

## Every session
1. Read this file; read the `PROJECT.md` section for the area you'll touch.
2. Ask the human which tracker tasks they are working on (or read them from the tracker if you
   have artifact tools).
3. Before writing code, load `/architecture-guard` and name the component that owns the change. Work in small steps
   on a feature branch; explain each step; run the tests (via `test-runner`).
4. When the change is implemented and tested, load `/deliver-pr` without being asked: commit, push, open the PR, wait for
   the GitHub Actions checks, fix failures, then tell the PR's author it is ready for review. Merge only when asked.
5. Before ending, write a short **log entry** for the human to paste into the tracker
   (template in `/session-ritual`): date · role (A/B) · type · what · why/result · **tracker task ids done**
   (e.g. `w2-01`). Also list any `proposed` decisions you added to §16.

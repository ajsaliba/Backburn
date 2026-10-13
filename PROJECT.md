# 🔥 Wildfire Containment with RL — Project Hub (v2)

> **What this file is:** our shared source of truth. Everything we know, decided, need, and must do lives here.
> Both of us edit it. Each of our Claude sessions reads it first (see §17).
> **Rule:** if it's not in this file, it's not decided. If it changes, it goes in the Decision Log (§16).

| | |
|---|---|
| **Course** | COE550 Reinforcement Learning, LAU (Byblos), Fall 2026 · Dr. Fouad Trad |
| **Team** | Charbel Chaaya · _teammate name_ |
| **Instructor approval** | ✅ Direction accepted. Deliverable dates + module 3 exam date: expected next week |
| **Tracker** | [Wildfire RL Command Board](https://claude.ai/artifact/AdnwnqpiFXV5EaT57Heu6G): overview · plan + checklist · work log (shared, live) |
| **Hard deadline** | Build done **Sun Nov 22** · Nov 23–29 = debug, verify, optimize, rehearse |
| **Spec status** | 🟢 **v1 spec FROZEN** (contract v1, 2026-10-13). Changes go through §16 |
| **Last updated** | 2026-10-13 by Charbel |
| **Repo** | https://github.com/ajsaliba/Wildfire-Multi-Agent |

---

## 1. The project in one paragraph

We build a simulated wildfire on a real Lebanese terrain map and train an RL **commander** that decides, every few minutes, where to send three types of limited resources:

- **Water-bombing helicopters**: fly to a dip site (sea/reservoir), fill a 700 L bucket, drop on the fire, fly back to refill
- **Ground crews**: move slowly, cut firebreaks, or spray water from their truck's tank (then drive off to refill)
- **Scout drones**: reveal where the fire actually is

**Goal:** burn as little as possible and protect villages, with limited aircraft, water, and people.
**Proof:** the learned policy beats standard dispatch rules on maps, ignitions, and winds it never trained on.

**One line:** *An RL commander learns to coordinate helicopters, ground crews, and drones to contain a simulated wildfire on real terrain, tested against real dispatch rules and an optimization baseline.*

### What it is NOT
- ❌ Not fire *prediction* (we don't predict whether a fire will start)
- ❌ Not real hardware (simulation only)
- ❌ Not an operational tool for Civil Defense (it's a decision-support study)
- ❌ Not full 3D fire physics (fire spreads on a 2.5D surface, like every operational fire model)

---

## 2. Why RL

- The fire **changes after every decision**: sequential, not one-shot.
- Resources **depend on each other**: drones find it, helicopters slow it, crews stop it.
- Wind, spotting, and the forecast are **uncertain**.
- **Refill trips and night grounding** create trade-offs over time. Sending a helicopter now means it's away later, and helicopters can't fly after dark. That is exactly what RL learns and fixed rules handle badly.

> "Why not a genetic algorithm?" A GA solves **one** fire from scratch each time. A trained policy reacts to **any new fire instantly**. Optimizers become our baseline.

---

## 3. Literature & gap (2024–2026)

| Work | What it does | Gap we fill |
|---|---|---|
| **FireCastRL** (arXiv 2601.14238, 2026) | PPO helicopter agent circles the fire front | Helicopter only. Authors list ground crews + multi-agent as *future work* |
| **MARL aerial suppression** (OpenReview ldJvKeDQ5A, 2025) | Decentralized PPO drones: move, drop, refill, hold | Drones only, one rule baseline |
| **Communication-aware MARL** (*Drones* 10(8):580, 2026) | Decentralized drones under realistic wind | ⚠️ Containment stayed limited. Simple sims overestimate performance |
| **DRL firebreak placement** (*Appl. Soft Comput.* 2025, arXiv 2404.08523) | DQN picks firebreak cells (Cell2Fire) | ⚠️ Only ~1.6–1.7% better than a heuristic |
| **FIRE-VLM** (WACV-W 2026, arXiv 2601.03449) | Drone tracks fire in a 3D digital twin | Monitoring only; heavy Unreal stack |
| **Drone + water truck scheduling** (*Drones* 9(7):464, 2025) | DRL schedules drones + mobile refill | Drones only |
| **OR models** (Donovan & Rideout 2003; Alvelos et al. 2025) | Integer programming for dispatch | Source for our optimization baseline |

**Our gap:** (1) **three** resource types under one commander, (2) **real refill trips + night grounding**, (3) a **strong optimization baseline**, (4) testing on **unseen real terrain**.

---

## 4. Lebanon context

- **Oct 2019:** fires across Chouf, Damour, Mechref, Aley, Metn; ~1,300–1,500 ha of forest lost in 48 h; foreign aircraft needed; **aircraft couldn't fly at night**.
- **Small fleet:** Sikorsky firefighting helicopters grounded since ~2013; army Huey II / AB 212 carry **~700–800 L buckets** (vs 4,000 L Sikorsky).
- Lebanon forecasts fire **danger** (CNRS-L, Balamand FireLab). Nothing supports the **response**. That's our angle.
- ⚠️ Lebanese numbers come from news/interviews, so we treat them as **assumptions** + sensitivity analysis.

---

## 5. 🧩 v1 SPEC: the environment (the contract both of us build against)

> 🟢 FROZEN as contract v1 on 2026-10-13. **Any change** = PR touching both sides + Decision Log entry + bump `CONTRACT_VERSION`.

### 5.1 Space & time

| Item | v1 value | Notes |
|---|---|---|
| **Cell** | 30 m × 30 m (900 m²) | ≈ ⅛ of a football field. Physics stores **averages**; the viewer draws real trees (§9) |
| **Map** | 128 × 128 cells ≈ 3.8 × 3.8 km **window centered on the fire**, cut from a larger region | 64×64 for early tests. Bigger region = move/tile the window, so the model never depends on region size |
| **Sector** | 16 × 16 cells = 480 m × 480 m | Used **only for commands**. 8 × 8 = 64 sectors |
| **Physics step** | 1 sim-minute | Fire spreads, units move |
| **Decision step** | every 5 sim-minutes | Commander acts |
| **Episode** | ≤ 6 h sim time (72 decisions) | "Initial attack" scope |
| **Start time** | random hour | So some episodes cross sunset |

### 5.2 What each cell stores

**Static (from map data, loaded once):**
| Layer | Source |
|---|---|
| Elevation → slope, aspect | Copernicus DEM GLO-30 |
| Fuel model (forest / shrub / grass / crop / non-fuel) | ESA WorldCover 10 m → mapped to standard fuel models (§5.7) |
| Canopy cover % (for tree drawing + fuel load) | Global tree cover data (Hansen 30 m) *or* fixed % per class (fallback) |
| Value weight | Village 100 · cedar reserve 50 · farm 20 · forest 1 · shrub 0.5 · grass 0.3 (🔴 draft, tune) |
| Road / track flag *(Could)* | OpenStreetMap roads, for faster crew-truck travel |
| Water point flag | Reservoirs, hydrants, tanker meeting points where crews refill (sea/large reservoirs also serve helicopters) |
| Non-fuel flag | Water, rock, road, bare, built-up |
| Dip-site flag | Large water body / sea edge |

**Dynamic (changes during the episode):**
| State | Meaning |
|---|---|
| `UNBURNED` | Can ignite |
| `BURNING` | Spreads to neighbors; burns for a fuel-dependent time |
| `BURNED` | No fuel left |
| `WET` | Water dropped; can't ignite for _k_ min, then `UNBURNED` |
| `FIREBREAK` | Fuel removed by a crew; can't ignite (spotting can still jump it) |
| `NONFUEL` | Never burns |

### 5.3 Fire physics

- **Spread speed (ROS)** from the **Rothermel** model, precomputed offline with `pyretechnics` into a lookup table: `(fuel model, moisture scenario, slope component, wind component) → m/min`.
- **Spread rule:** each physics minute, a burning cell ignites neighbor _j_ with `p = 1 − exp(−ROS_ij · Δt / d_ij)` (8 neighbors, direction-aware wind + slope).
- **Moisture:** per episode, pick a standard dead-fuel moisture scenario (very dry / dry / moderate). **Daily cycle:** one class drier in the afternoon, one class wetter at night. Temperature, humidity, sun, and season all act **through moisture**.
- **Spotting (surprise):** under strong wind, a burning cell can ignite a cell 2–5 cells downwind with small probability.
- **Wind:** speed + direction sampled per episode; **v2:** one random wind shift mid-episode.
- **Out of scope:** rain, crown-fire physics, smoke.

### 5.4 Units: scripted, reactive, not learning

The commander gives each unit a **sector + mode**. The unit's script then reads the environment and acts.

| Unit | Modes | Script behavior |
|---|---|---|
| 🚁 **Helicopter** ×2 | `DROP` · `REFILL` · `HOLD` | Fly to sector → **on arrival** pick the burning cell closest to the most-threatened asset, aiming slightly **ahead of the front** (threat map) and **upwind** (water drift) → drop 700 L (≈ wets 1 cell) → auto-refill when empty (fly to dip site, fill, fly back) → **auto-refuel** at base when fuel is low → **grounded at night**, returns to base |
| 👷 **Crew** ×2 (engine crew: people + truck with water tank) | `LINE` (indirect: cut firebreak along the sector edge facing the fire) · `ATTACK` (direct: **spray water** on the fire edge from the tank) · `REFILL` (drive to nearest water point and fill) · `RETREAT` | Move to sector at terrain-limited speed → `LINE` converts cells to firebreak at production rate · `ATTACK` wets burning/edge cells and drains the tank → **auto-refill** when the tank is empty (travel + fill time count) → **auto-retreat** if fire is within 2 cells (safety) → works at night |
| 🛸 **Drone** ×2 *(W5, Should)* | `SCAN` · `HOLD` · `RETURN` | Lawnmower pattern over sector, reveals ~7×7 cells around it → battery swap when low → flies at night (thermal) |

**"Reporting back" = the observation:** positions, status, water, crew progress, and the drone-revealed fire map all appear in what the commander sees next step.

**Stretch (robotics backup):** replace the helicopter's drop script with a learned "pilot" policy (continuous control, bucket swing, water drift).

#### Fleet & logistics: what we model, and when

| Parameter | Phase 1 (v1, fixed) | Phase 2 (W4–W5) | Could / Out |
|---|---|---|---|
| **Fleet size** | Fixed: 2 helicopters · 2 crews · 2 drones | **Variable per episode** inside fixed max slots (3 heli · 4 crews · 4 drones); empty slots masked | More than the max needs retraining |
| **Helicopter water** | 700 L bucket, dip-site refill | — | — |
| **Helicopter fuel** | Endurance ≈ 2 h, then ≈ 20 min refuel at base (🔴 assumption) | — | — |
| **Helicopter flight hours/day** | — | — | Out: a 6 h episode never reaches daily limits |
| **Drone battery** | 30 min flight + 10 min swap | — | — |
| **Unit unavailable** (injury, breakdown, maintenance) | — | Random event: a slot is masked mid-episode | — |
| **Crew fatigue** | — | — | Could: line-cutting rate drops after 4 h |
| **Crew water** | Truck tank (≈ 1,500 L 🔴), used in `ATTACK`; refill trips to water points (travel + ≈ 10 min fill 🔴) | — | — |
| **Crew truck fuel** | — | — | Out: a truck's fuel outlasts a 6 h episode |
| **Shifts / reinforcements** | — | — | Could: "reinforcement arrives at time T" event. Shift changes are out (6 h episode) |

**Rule:** the commander always sees each slot's availability, water, fuel, and battery in the status vector, so it learns to plan around them.

### 5.5 Observation: what the commander sees

**Map tensor**: `float32[C=14, 128, 128]`
| # | Channel | # | Channel |
|---|---|---|---|
| 0 | burning | 7 | slope |
| 1 | burned | 8 | value map (log-scaled) |
| 2 | wet (remaining time, 0–1) | 9 | **threat map**: est. time until fire reaches each cell (0–1, higher = sooner) |
| 3 | firebreak | 10 | helicopter positions |
| 4 | non-fuel | 11 | crew positions |
| 5 | spread potential (ROS now, normalized) | 12 | drone positions |
| 6 | elevation (normalized) | 13 | seen mask (all 1s in v1; drones in v2) |

**Status vector**: `float32[~40]`
- time of day (sin, cos), night flag, minutes until dark (normalized)
- wind speed, wind direction (sin, cos)
- **noisy forecast** for the next hour: wind speed, direction (sin, cos)
- moisture scenario (one-hot)
- per unit (fixed slots): available flag, x, y, status one-hot (idle / traveling / working / refilling / grounded), water fraction, fuel or battery fraction, current sector, current mode

> v1 = fire fully visible. v2 (with drones) = only seen cells show fire → **POMDP**.

### 5.6 Action, outputs, reward

**Action:** `MultiDiscrete` with one **sector** (0–63) + one **mode** per unit slot. Modes per type: helicopter 3 (`DROP`, `REFILL`, `HOLD`) · crew 4 (`LINE`, `ATTACK`, `REFILL`, `RETREAT`) · drone 3 (`SCAN`, `HOLD`, `RETURN`).
- v1 (2 heli · 2 crews · 2 drones): `[64,3, 64,3, 64,4, 64,4, 64,3, 64,3]`.
- **Priorities from day one:** this per-unit "where + what" action, the value map, the threat map, and the value-weighted reward are all in v1, so the commander learns what to protect first from the start. Two simultaneous fires come in W4; three in W5.
- Repeating the same order = "keep doing it" (no penalty).
- Impossible actions (e.g. `DROP` at night) are **masked** (`MaskablePPO` from `sb3-contrib`).

**`env.step(action)` returns:** `obs, reward, terminated, truncated, info`
- `info`: `burned_ha`, `value_lost`, `water_used_L`, `flight_min`, `crew_min`, `fire_out` (bool), per-unit status

**Reward per decision step (draft):**
```
r = − Σ value(cells newly burned) / V_norm      # main signal: what we lost, weighted
    − 0.001 · helicopter flight minutes         # small cost: don't waste flights
    − 10 · (crew caught by fire)                # safety: never trap a crew
    + 5 · (fire out before time limit)          # containment bonus
γ = 0.99 per decision step (≈ 8 h horizon)
```
**Never reward activity** (drops made, lines cut). The agent would farm it. Reward **outcomes** only.

**Episode ends:** `terminated` = no burning cells · `truncated` = 6 h limit.

### 5.7 Scenario sampling (per episode)

| Variable | Range (🔴 draft) |
|---|---|
| Map tile | Random from **training tiles**; test tiles held out |
| Ignition | Burnable cell, weighted by NASA FIRMS fire history |
| Number of fires | 1 in v1 (often near a village or farm, to force priority choices) · **2 simultaneous** from W4 · **up to 3** in W5 |
| Map variation | Each episode: random crop of a training tile + rotate/flip (wind rotated to match) + small seeded noise on fuel load and canopy + mild terrain warping. Prevents memorizing one map |
| Fleet | Fixed in v1 · sampled up to the max slots in Phase 2 |
| Wind | 2–12 m/s; direction from fire-season climatology; "hot dry wind" scenario like Oct 2019 |
| Moisture | very dry / dry / moderate (fire season June–Oct) |
| Start hour | 0–23 h |
| Dispatch delay | 15–30 min before units arrive |
| Dip-site distance | 5–15 km (scenario parameter) |

### 5.8 Parameters (🔴 = assumption, put in sensitivity analysis)

| Parameter | Value | Confidence |
|---|---|---|
| Bucket | 700 L | 🟡 news/interviews |
| Fill time | 1.5 min | 🟡 industry sources |
| Helicopter speed (loaded) | 2 km/min (~120 km/h) | 🔴 check Huey II spec |
| One drop covers | ≈ 1 cell (at ~1 L/m² coverage) | 🟡 approximate |
| Wet duration _k_ | 30 min | 🔴 |
| Crew walk speed | ~3 km/h, slower uphill | 🔴 |
| Crew line rate | _from NWCG tables by fuel_ | 🟡 US data |
| Crew truck tank | ≈ 1,500 L | 🔴 typical light wildland engine; check Civil Defense trucks |
| Crew water use in `ATTACK` | ≈ 200 L per cell wetted (≈ 1 cell/min) → ~7 min of attack per tank | 🔴 |
| Crew refill | Travel to nearest water point + ≈ 10 min fill | 🔴 |
| Helicopter fuel | ≈ 2 h endurance, ≈ 20 min refuel at base | 🔴 |
| Drone speed / footprint / endurance | 10 m/s · 7×7 cells · 30 min + 10 min swap | 🔴 |
| Burn duration per cell | grass 2 · shrub 8 · forest 20 min | 🔴 |
| Night (helicopters grounded) | 18:00–06:00 | 🟡 simplified |
| WorldCover → fuel model | tree→timber litter/understory · shrub→shrub (maquis) · grass→grass · crop→low grass · built/bare/water→non-fuel | 🟡 our mapping, verify with fuel-model guide |

---

## 6. The learning setup

- **Formally:** an **MDP** (v1, full view) → **POMDP** (v2, drones). The transition model exists inside the simulator, but we **don't write it down** → **model-free RL**.
- **One learner:** the commander. Units are scripts, so it's single-agent RL with **temporally extended actions** (hierarchical / options view).
- **Course stages:**
  1. **Abstract sector MDP** (~2,500 states: fire level per sector × helicopter location × water) → transitions **estimated by simulation** → **value iteration / policy iteration** (exact optimum) → **tabular Q-learning** on the same → compare. *(Module 3 + Q-learning.)*
  2. **Full grid** → **PPO** with a CNN (function approximation).
- **Speed-ups:** warm start by **behavior cloning** from the best baseline, then PPO fine-tune · **curriculum** (small map, low wind → full).
- **No pretrained models** exist for this; the commander trains from scratch.
- **Priorities and sacrifice are learned, not programmed.** The reward weights what is lost (village 100 vs forest 1), and the observation shows the value map and the threat map. Given training scenarios where it matters (several fronts, fires near villages, too few units), the commander learns when to **split** units across fronts and when to **concentrate** everything on the village and let forest burn. We verify this after training by logging where units were sent versus where the threat was.

---

## 7. How we know it works

**Baselines (weakest → strongest), same interface as the agent:**
1. Do nothing · 2. Random · 3. Nearest flames · 4. Head-fire first · 5. Protect assets first (uses threat map) · 6. **Rolling optimization** (assignment problem re-solved every decision) ⭐

**Metrics:** hectares burned · value lost · time to fire-out · water used / flight minutes · crew safety violations.
**Success:** beats baselines 4–6 on **held-out tiles + ignitions + winds**, ≥5 seeds, mean ± 95% CI.
**Protocol:** test set frozen in W2 · every result = config + seed + git commit · every plot shows baselines next to RL.

---

## 8. Scope under the deadline (MoSCoW)

| | Items |
|---|---|
| 🟢 **Must** | Real terrain tiles · fire engine (Rothermel table, moisture, wind) · helicopters + crews (scripts) · **crew water + refill trips** · **value-weighted priorities (value + threat maps)** · **map variation** · baselines 1–5 · abstract MDP DP + Q-learning · PPO commander · held-out evaluation · **2.5D replay viewer** |
| 🟡 **Should** | Night grounding · threat map · spotting · wind forecast + shift · drones (POMDP) · baseline 6 (optimization) · live mode with click-to-ignite · behavior-cloning warm start · helicopter fuel · **variable fleet + unit-unavailable events** · **1–3 simultaneous fires** |
| 🔵 **Could** | Heavy-sim validation (ForeFire/ELMFIRE) · wind particles · satellite texture · RL helicopter pilot · more tiles · crew fatigue · reinforcements |
| ⚪ **Won't (this semester)** | Unity · decentralized multi-agent · full 3D fire · launching training from the UI · crew truck fuel · shift changes |

### 8.1 Limitations & main risks

| | |
|---|---|
| **Fuel data** | No Lebanese fire-behavior fuel map (FireLab / CNRS-L not contacted). We map public land cover (ESA WorldCover) to standard fuel models. **Stated limitation.** |
| **Parameters** | Bucket size, speeds, line rates, wet duration come from news, industry, or US tables → sensitivity analysis |
| **Water effect** | Simplified (wet cells resist ignition for _k_ min), like every paper |
| **Compute** | Assume **no LAU GPU**: CPU (14 cores) + RTX 4050 laptops, Colab backup. Code runs on any CUDA GPU if LAU grants access |
| **Risk: schedule** | 6 build weeks. Week-4 checkpoint cuts Should items if PPO isn't beating baselines |
| **Risk: RL vs rules** | RL may beat strong rules by only a little (firebreak paper: ~1.6%). Report honestly |
| **Risk: reward hacking** | Watch replays every week in the viewer |
| **Risk: viewer scope** | Viewer never blocks the RL work; 2D fallback always exists |

---

## 9. 🖥️ Visualization: 2.5D web viewer

**Principle:** physics computes **cell averages**; the viewer **draws** them as a real-looking landscape. Same as any game engine.

| Priority | Feature | How |
|---|---|---|
| P0 | Isometric terrain, rotate / zoom / pan | Three.js mesh from DEM heightmap + OrbitControls |
| P0 | Trees, lakes, bare land, villages | Instanced low-poly trees, count from canopy % per cell (seeded random positions) · water plane · flat colors for bare/built |
| P0 | Fire states on the terrain | Burning = glowing orange/red + flicker · burned = dark, charred trunks · wet = blue tint · firebreak = brown strip |
| P0 | Units moving to scale | Low-poly helicopter / crew truck / drone, smooth interpolation between sim frames, bucket drop animation |
| P0 | Replay controls + metrics panel | Play / pause / speed / scrub timeline · burned ha, value lost, water used, live charts |
| P1 | Live mode | Run a policy live, click to ignite, change wind, "inject surprise" (wind shift) |
| P1 | Side-by-side | RL vs baseline on the same seed |
| P2 | Wind particles + smoke | GPU particle streamlines |
| P2 | Satellite texture | Sentinel-2 true-color (free) draped on terrain |
| P2 | Debug overlays | Sector grid, threat map heatmap, agent's chosen sectors |

**Fallback (day 1):** 20-line matplotlib top-down animation for debugging.
**Demo safety:** replay mode works **without a backend** (static files), so we can deploy it (e.g. Netlify) and never depend on a live server during the presentation.

---

## 10. 🛠️ Tech stack

| Layer | Choice | Why |
|---|---|---|
| Simulation | Python 3.11 · NumPy (+ Numba if too slow) | Fast, readable |
| GIS prep | `rasterio`, `numpy` | Load DEM/WorldCover once → `.npz` |
| Fire physics (offline) | `pyretechnics` | Rothermel lookup table |
| RL | `gymnasium` · `stable-baselines3` + `sb3-contrib` (MaskablePPO) · PyTorch | Standard, documented |
| Optimization baseline | `scipy.optimize.linear_sum_assignment` / OR-Tools | Simple assignment |
| Tracking | TensorBoard | Free, local |
| API server | **FastAPI + WebSocket** (uvicorn), localhost | Serves maps, episodes, live runs |
| Frontend | **React + TypeScript + Tailwind CSS (Vite)** · **Three.js via React Three Fiber + drei** · uPlot for live charts | Team decision 2026-10-13. Keep per-frame sim data in refs (`useFrame`), not React state, so rendering never lags; instanced meshes for trees |
| Storage | **Files, no database** | `.npz` maps, gzipped JSON episodes, SB3 `.zip` models, YAML configs |
| Security | None needed: localhost only, no users, no login | Don't overengineer |

### 10.1 API (contract between backend and frontend)
```
GET  /api/maps                 → [{id, name, size, bbox}]
GET  /api/maps/{id}            → meta + static layers (heightmap, fuel, canopy, value)
GET  /api/runs                 → saved episodes [{id, map, policy, seed, metrics}]
GET  /api/runs/{id}            → episode file (§10.2)
POST /api/live                 → {map_id, policy, seed, overrides} → {session_id}
WS   /api/live/{session_id}    → server sends frames; client sends:
                                 {cmd: "pause"|"resume"|"step"|"ignite", x, y}
                                 {cmd: "set_wind", speed, dir} · {cmd: "wind_shift"}
GET  /api/training             → training runs + reward curves (read from logs)
```
Training itself runs from the **command line**: `python -m src.agents.train --config configs/ppo_v1.yaml`.

### 10.2 Episode file (what the viewer plays)
```json
{
  "contract_version": 1,
  "header": {"map_id": "chouf_01", "policy": "ppo_v3", "seed": 42,
             "config": {...}, "start_hour": 14.5},
  "frames": [
    {"t": 0,
     "fire": [[1234, "BURNING"], [1235, "WET"]],          // only cells that changed
     "units": [{"id": "heli_1", "type": "heli", "x": 812.0, "y": 1430.5,
                "status": "traveling", "water": 700, "order": [27, "DROP"]}],
     "events": [{"type": "drop", "x": 900, "y": 1500, "liters": 700}],
     "wind": {"speed": 6.2, "dir": 270},
     "metrics": {"burned_ha": 0.9, "value_lost": 3.2}}
  ]
}
```
Positions in **meters** from the map's top-left corner. Cell index = `row * 128 + col`.

---

## 11. 🤝 How we stay in sync (contract-first)

This is how multi-person full-stack teams avoid mismatches:
1. **Contract first:** §5 + §10 are the contract. Mirrored in code as `src/contract.py` and `web/src/contract.ts`.
2. **Mocks on day 1:** a fake environment + one sample episode file are committed first, so **nobody waits** on anybody.
3. **Changes:** any contract change = PR touching **both** sides + Decision Log + `CONTRACT_VERSION + 1`.
4. **GitHub:** protected `main` · one branch per feature · PR reviewed by the other person within 24 h · PRs under ~400 lines · tasks as Issues on a **GitHub Projects board** (closing a PR auto-closes its issue, so the board updates itself).
5. **Rhythm:** Monday 30-min plan · Thursday 15-min check-in · Sunday: show each other something running.
6. **Both understand everything:** reviewing each other's PRs is how. Each module gets a short `docs/how-<module>-works.md`.

---

## 12. 👥 Who does what (proposed, swap freely)

| Person A: Engine & Brain | Person B: Baselines, Eval & App |
|---|---|
| Map pipeline (DEM, WorldCover, fuel, value, tiles) | Baselines 1–6 (on mock env first) |
| Fire engine + Rothermel table + sanity tests | Abstract sector MDP → value iteration + Q-learning |
| Unit scripts (heli, crew, drone) | Evaluation harness + plots + ablations |
| Gymnasium env + episode recorder | FastAPI server |
| Threat map | 2.5D web viewer |
| PPO training (+ behavior cloning, curriculum) | Live mode |

**Suggestion:** whoever has the web experience takes B.

---

## 13. 📅 Roadmap (6 build weeks + 1 buffer)

| Week | Dates | Person A | Person B | ✅ Done when… |
|---|---|---|---|---|
| **0** | Mon Oct 12 – Tue Oct 13 | Meeting: freeze §5 + §10 · repo setup | Mock env + sample episode file | Contract 🟢 FROZEN |
| **1** | Oct 12 – 18 | Map pipeline (1 Chouf tile) · fire engine v0 (spread + wind + slope) · matplotlib debug view | Viewer: terrain + trees from mock · baselines 1–3 on mock | Fire spreads on real terrain; viewer shows a forest |
| **2** | Oct 19 – 25 | Rothermel table + moisture cycle · heli + crew scripts (incl. crew water + refill) · value map · map variation generator · env API · sanity tests · **freeze sim + test set** | Abstract MDP + **value iteration** · baselines 4–5 · viewer plays real episodes | Sanity tests pass; DP optimum found |
| **3** | Oct 26 – Nov 1 | PPO, helicopter only · threat map · night grounding · helicopter fuel | **Q-learning** vs DP · eval harness · FastAPI server | PPO beats baseline 3 on held-out seeds |
| **4** | Nov 2 – 8 | PPO with crews · **2 simultaneous fires** (priority conflicts) · behavior-cloning warm start · spotting + wind shift | Live mode (click to ignite) · side-by-side view · baseline 6 (optimization) | Commander with heli + crews beats baselines 4–5 |
| **5** | Nov 9 – 15 | Drones + POMDP · Phase 2: variable fleet, unit-unavailable events, up to 3 fires · more tiles | Ablations runner · fleet picker in the viewer · P2 visuals if time | Drones work; agent handles different fleets; ablation results |
| **6** | Nov 16 – 22 | Final training runs · (Could: ForeFire validation) | Final eval tables + plots · demo build (static deploy) | **All results + demo done** |
| **7** | Nov 23 – 29 | Debug · verify · optimize · report · rehearse | same | Ready to present |

⛳ **Checkpoint end of W4:** if PPO isn't beating baselines 4–5, freeze features and spend W5–6 on reward/training fixes. Drones become Could.
⚠️ **Exams:** module 3 exam overlaps W1–W2. Plan lighter days around it.

---

## 14. Repo structure

```
wildfire-rl/
├── PROJECT.md                 ← this file (full spec)
├── CLAUDE.md                  ← short rules + contract for Claude Code
├── README.md                  ← install + run
├── configs/                   ← YAML: scenarios, units, reward, training
├── data/
│   ├── raw/                   ← DEM, WorldCover, (gitignored)
│   └── maps/<tile_id>/        ← static.npz + meta.json
├── src/
│   ├── contract.py            ← shared constants, enums, CONTRACT_VERSION
│   ├── mapprep/               ← GIS → tiles
│   ├── fire/                  ← ROS table, spread, moisture, spotting
│   ├── units/                 ← heli, crew, drone scripts
│   ├── env/                   ← Gymnasium env + mock env + recorder
│   ├── baselines/             ← rules 1–5, optimizer 6
│   ├── agents/                ← abstract MDP (DP, Q-learning), PPO, BC
│   ├── eval/                  ← test-set runner, metrics, plots
│   └── server/                ← FastAPI app
├── web/                       ← Vite + TS + Three.js viewer (src/contract.ts)
├── tests/                     ← sanity tests (§15)
├── experiments/               ← one folder per run: config + seed + commit + logs
└── docs/                      ← proposal, research report, how-it-works notes, figures
```

---

## 15. Simulator sanity tests (must pass before freezing)

- [x] No wind, flat, uniform fuel → roughly symmetric spread — `test_no_wind_flat_uniform_is_roughly_symmetric`
- [x] Wind → fire elongates downwind — `test_wind_elongates_fire_downwind`
- [x] Upslope faster than downslope — `test_upslope_faster_than_downslope`
- [x] Firebreak stops spread at low wind (spotting off) — `test_firebreak_stops_spread_at_low_wind_without_spotting`
- [x] `WET` cells don't ignite for _k_ min, then can — `test_wet_cells_do_not_ignite_for_k_minutes_then_can`
- [x] `NONFUEL` never burns — `test_nonfuel_never_burns`
- [x] Spread rates in range of reference values — checked against Anderson (1982) published ROS (±15 %, actual ≤ 8 %), not `pyretechnics` (see docs/knowledge/implementation-decisions.md D1) — `tests/test_rothermel.py`
- [x] Dry afternoon spreads faster than humid night — `test_dry_afternoon_spreads_faster_than_humid_night`
- [x] Helicopter refill cycle time = 2 × distance / speed + fill time (+ 0.5 min drop) — `test_helicopter_refill_cycle_time`
- [x] Same seed → identical episode — `test_same_seed_gives_identical_fire`, `test_same_seed_gives_identical_episode`
- [x] Speed: ≥ 1,000 physics steps/s on 128×128 — measured ≈ 1,100–1,180 fire-only (large fire), full env ≈ 89 decisions/s (`scripts/benchmark.py`, 2026-10-13)

---

## 16. 📌 Decision log (newest first)

| Date | Decision | Why | Status |
|---|---|---|---|
| 2026-10-13 | **v1 spec frozen** as contract v1 | Start building | ✅ team |
| 2026-10-13 | Priorities learned from v1: value map + threat map + value-weighted reward + per-unit sector/mode; 2 fires from W4, 3 in W5 | Team wants priority learning from the start | ✅ team |
| 2026-10-13 | Crews = engine crews with a water tank: new `ATTACK` (spray) + `REFILL` modes; refill travel + fill time count | Refill timing for crews enters the decision, like helicopters | ✅ team |
| 2026-10-13 | Map variation per episode (crop, rotate/flip, fuel/canopy noise, terrain warp) | Avoid memorizing one map | ✅ team |
| 2026-10-13 | Cedar reserves added: Shouf Biosphere Reserve (in the Chouf tile) + Tannourine / Horsh Ehden / Bsharri as candidates; cedar value weight 50 | Team request; high-value asset to protect | ✅ team |
| 2026-10-13 | Fleet & logistics phased: fixed fleet in v1; variable fleet (max slots + masking), unit-unavailable events, 1–3 simultaneous fires in Phase 2; helicopter fuel added; crew fatigue/reinforcements = Could; crew water/fuel + shifts = Won't | Keep v1 learnable; add realism once the pipeline works | ✅ team |
| 2026-10-13 | Frontend: React + TypeScript + Tailwind + React Three Fiber | Team's web skills; smooth 2.5D | ✅ team |
| 2026-10-13 | Assume no LAU GPU; public data only; fuel map = stated limitation | Not yet requested / no contact | ✅ team |
| 2026-10-13 | Map tiles chosen from NASA FIRMS fire history + known events; Chouf 2019 area held out for testing | Data-driven, lets us compare with a real fire | ✅ team |
| 2026-10-11 | Deadline: build by Nov 22, buffer Nov 23–29 → 6-week plan + MoSCoW scope | Time | ✅ team |
| 2026-10-11 | Web 2.5D viewer (Three.js) instead of Unity; Unity → Won't | Faster, our skills, no C# rewrite | ✅ team |
| 2026-10-11 | Units = scripted reactive behaviors; only the commander learns | Debuggable; hierarchical RL | ✅ team |
| 2026-10-11 | Commands at **sector** level (64 sectors × 3 modes per unit) | Learnable action space | ✅ team |
| 2026-10-11 | DP/Q-learning on **abstract sector MDP**, not the cell grid | Cell-grid state space is astronomically large | ✅ team |
| 2026-10-11 | Weather enters physics via **fuel moisture** + daily cycle | Rothermel uses moisture, not temperature | ✅ team |
| 2026-10-11 | No database, no auth; files + localhost FastAPI. Generated maps stored as **seed + parameters**, not data. Optional SQLite file later to index experiment results | A DB doesn't speed up training (everything runs in RAM); adds setup + failure points | ✅ team |
| 2026-10-11 | Size generalization: fixed-size **fire-centered window** + fixed sector size in meters; unit slots fixed max + masked | Model works on any region size and unit count without retraining the architecture | ✅ team |
| 2026-10-11 | Training maps = real tiles + variations (rotate/flip, fuel and terrain perturbation, same seedable generator) | More variety → generalization; test tiles stay untouched | ✅ team |
| 2026-10-06 | Proposal submitted | — | ✅ |
| 2026-09-29 | Fast Rothermel-based grid for training; heavy sim for validation | Speed vs realism | ✅ |
| 2026-09-29 | Wildfire containment chosen | Optimization + visual + relevance | ✅ |
| _date_ | **Dr's feedback:** _paste here_ | | |

---

## 17. 🤖 For our Claude sessions

- **Claude Code:** `CLAUDE.md` at the repo root is a short companion file (loads automatically every session). It holds the contract and rules and points here for details. Keep both files in the repo.
- **Claude chat / Projects:** keep this file in the Project; re-upload after big changes.
- **Shared tracker:** [Wildfire RL Command Board](https://claude.ai/artifact/AdnwnqpiFXV5EaT57Heu6G). Both teammates need **Contributor** access or higher. Claude sessions that have artifact tools (the claude.ai chat) can read it and tick tasks / add log entries (collections `tasks`, `log`, doc `settings/team`). Claude Code in VS Code may not have those tools: it ends each session with a log entry for you to paste in.
- **Session start ritual:** (1) read this file, (2) read open tasks for the current week from the tracker, (3) work, (4) tick tasks + add a log entry (what, why, result) before ending.

**Rules for Claude on this project:**
1. Read this whole file first.
2. Never change §5 or §10 (the contract) without telling us to log it in §16 and bump `CONTRACT_VERSION`.
3. Never report an RL result without baselines next to it. Never touch the frozen test set.
4. Simple, readable NumPy over clever code. We must explain every line.
5. Teach step by step; explain *why*.
6. Flag every assumption. Be honest when RL isn't winning.

---

## 18. ❓ Open questions

- [x] Dr's approval: direction accepted
- [ ] Official deliverables + dates: expected next week
- [ ] Module 3 exam date: expected next week
- [ ] Tiles: confirm with NASA FIRMS history in W1. Candidates: **Chouf** incl. the **Shouf Biosphere Reserve cedars** · **Damour / Mechref** (Oct 2019, held out for testing) · **Akkar** (Qobayat, Qammouaa, Mechmech) · **Bentael** (Byblos) · cedar reserves **Tannourine, Horsh Ehden, Bsharri (Cedars of God)**. Note: high-altitude cedar stands burn less often than coastal pine, so they serve best as a high-value asset next to fire-prone pine/oak slopes
- [x] LAU GPU: assume none
- [x] FireLab / CNRS-L: not contacted → public data only (limitation)
- [x] UI framework: React + TypeScript + Tailwind + React Three Fiber

---

## 19. 📚 Learning & roadblock log

> What we learned, what broke, how we fixed it. Becomes the "challenges" section of the report.

| Date | Who | What happened / what we learned |
|---|---|---|
| | | |

---

## 20. Glossary

| Term | Meaning |
|---|---|
| **Cell** | 30 × 30 m piece of land; the physics unit |
| **Sector** | 16 × 16 cells; the command unit |
| **ROS** | Rate of spread (m/min) |
| **Rothermel model** | Standard equations for surface fire spread from fuel, moisture, slope, wind |
| **Fuel moisture** | % water in dead vegetation; where temperature/humidity/season act |
| **Spotting** | Embers carried by wind igniting new fires ahead of the front |
| **Indirect attack** | Cutting line away from the fire, using roads/ridges as anchors |
| **Threat map** | Estimated time until fire reaches each cell |
| **Dip site** | Where a helicopter refills |
| **MDP** | States, actions, transitions P, reward R, discount γ |
| **POMDP** | MDP where the agent sees only an **observation**, not the full state (e.g. fire hidden until a drone scans it) |
| **Model-free RL** | Learns from experience without knowing P |
| **Value / policy iteration** | Exact DP solutions when P is known (our abstract MDP) |
| **Q-learning** | Model-free, tabular: learns value of each (state, action) |
| **Function approximation** | Neural net replaces the table when states are too many |
| **PPO** | Policy-gradient method: the network outputs action probabilities. After playing, it raises the probability of actions that did **better than expected** (advantage) and lowers the rest. "Proximal" = each update is **clipped** so the policy changes only a little at a time (stable). Has an **actor** (policy) and a **critic** (value estimate) |
| **Action masking** | Hiding impossible actions from the agent |
| **Behavior cloning** | Supervised learning that copies a baseline's actions; used as a warm start |
| **Curriculum** | Train on easy cases first, then harder |
| **Ablation** | Remove/change one thing to measure its effect |
| **Reward hacking** | Agent scores well by exploiting a sim flaw instead of solving the task |

---

## 21. Backup ideas

- Jbeil–Beirut e-bus charging & dispatch · Water rotation scheduling (EPANET/WNTR) · Games: Backgammon + Mahbouseh, Likha

---

## 22. References

1. Mathur et al., *Spatiotemporal Wildfire Prediction and RL for Helitack Suppression*, arXiv:2601.14238, 2026
2. *MARL for Coordinated Aerial Wildfire Suppression*, OpenReview ldJvKeDQ5A, 2025
3. *Communication-Aware Decentralised MARL for UAV-Based Wildfire Suppression*, Drones 10(8):580, 2026
4. Murray et al., *Deep RL for Optimal Firebreak Placement*, Applied Soft Computing, 2025 (arXiv:2404.08523)
5. Webb et al., *FIRE-VLM*, WACV Workshops 2026 (arXiv:2601.03449)
6. *Cooperative Drone and Water Supply Truck Scheduling Using DRL*, Drones 9(7):464, 2025
7. Alvelos et al., *Dispatching, Positioning and Routing Resources for Wildfire Initial Attack*, Networks, 2025
8. Donovan & Rideout, *An Integer Programming Model to Optimize Resource Allocation for Wildfire Containment*, Forest Science, 2003
9. Tools: [pyretechnics](https://github.com/pyregence/pyretechnics) · [ForeFire](https://github.com/forefireAPI/forefire) · [ELMFIRE](https://elmfire.io) · [Stable-Baselines3](https://stable-baselines3.readthedocs.io) · [sb3-contrib](https://sb3-contrib.readthedocs.io) · [Three.js](https://threejs.org) · [FastAPI](https://fastapi.tiangolo.com)
10. Data: Copernicus DEM GLO-30 · ESA WorldCover · Sentinel-2 · ERA5 · NASA FIRMS · Hansen Global Forest Change · NWCG fireline production tables

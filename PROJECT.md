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
| **Spec status** | 🟢 **contract v2** (2026-10-22: window W from config, obs W/2 pooled 2 × 2, sectors W/8, escape term; v1 frozen 2026-10-13). Changes go through §16. Reward numbers decided and crown-fire proxy accepted on 2026-10-14 (§5.6, §5.3). sim-v2 freeze **Oct 31 – Nov 1** (team 2026-10-24; was Oct 29) · window **192** (team 2026-10-24) |
| **Last updated** | 2026-10-24 by Charbel (speed step: window 192, optional Numba, threat map on the pooled grid, §15 budget at 192, freeze Oct 31 – Nov 1) |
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

> 🟢 FROZEN as contract v1 on 2026-10-13; **contract v2 on 2026-10-22** (D72, D74: window W × W from config, agent grid W/2 pooled
> 2 × 2, sectors W/8, `escape` reward term + `info["escaped"]`); W = 192 since 2026-10-24 (D89). Phase 4 adds fleet slots/statuses
> to v2 before the sim-v2 freeze (Oct 31 – Nov 1). The frozen web viewer (`web/src/contract.ts`) and the frozen C++ core (`WfContract.h`) stay at v1.
> **Any change** = PR + Decision Log entry + bump `CONTRACT_VERSION`.
>
> **What "frozen" covers:** shapes, channel order, unit slots, modes, reward *terms*, episode-file format. **What it does not cover:** numbers (value weights, speeds, tank sizes, `V_norm`, penalties). Numbers live in `configs/*.yaml`, can be tuned without a version bump, but every change still gets a §16 row.

### 5.1 Space & time

| Item | Value (contract v2, 2026-10-22) | Notes |
|---|---|---|
| **Cell** | 30 m × 30 m (900 m²) | ≈ ⅛ of a football field. Physics stores **averages**; the viewer draws real trees (§9) |
| **Map** | W × W cells **window centered on the fire**, cut from a larger region; W = `scenario.window.cells` = 128 (3.84 km) or 192 (5.76 km), chosen by measurement (Phase 2, D75). The agent sees it pooled 2 × 2 (§5.5) | 64×64 for early tests. Bigger region = move/tile the window, so the model never depends on region size |
| **Sector** | W/8 × W/8 cells (16 = 480 m at W 128; 24 = 720 m at W 192) | Used **only for commands**. 8 × 8 = 64 sectors |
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
| Non-fuel flag | Water, rock, road, bare |
| Built-up / village cells | **Burnable**, with a low-spread "urban interface" fuel: fire can reach and destroy them (value 100 per cell) but they don't drive spread. *(D6, accepted 2026-10-14. Before this, the spec said built-up = non-fuel, which made the village value impossible to lose.)* |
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

- **Spread speed (ROS)** from the **Rothermel (1972)** surface-fire model, **implemented in-house in NumPy** and precomputed into a lookup table: `(fuel model, moisture scenario, slope component, wind component) → m/min`. Validated against Anderson (1982) published spread rates (error ≤ 8 %, test `tests/test_rothermel.py`). *(D1, accepted 2026-10-14: replaces the planned `pyretechnics` dependency; `pyretechnics` stays an optional cross-check, Could.)*
- **Spread rule:** deterministic arrival-time accumulator (Fix A, team 2026-10-14; minimum travel time, Finney 2002): each unburned cell keeps one progress value per incoming direction, a burning neighbour advances it by ROS·Δt/d each sub-step, and the cell ignites when one reaches 1, so fronts move at exactly the Rothermel speed. **16 directions** (8 grid + 8 knight neighbours, S2, 2026-10-18); a knight move needs fuel in the 2 cells it passes between. Burn-out: a cell keeps burning past its flaming time only for fronts that will arrive within **120 min** (target-fuel smoulder rule, D67), at most 360 min (per-fuel cap). Per-cell lognormal ROS noise σ 0.15. Details: `docs/how-fire-works.md`, `src/fire/spread.py`. *(The original v1 text used a stochastic rule p = 1 − exp(−ROS·Δt/d) with 8 neighbours; replaced because it ran fronts 4× too fast.)*
- **Moisture:** per episode, pick a standard dead-fuel moisture scenario (very dry / dry / moderate). **Daily cycle:** one class drier in the afternoon, one class wetter at night. Temperature, humidity, sun, and season all act **through moisture**.
- **Spotting (surprise):** under strong wind (> 6 m/s), a flaming shrub/forest/village cell can ignite a cell 2–5 cells downwind with small probability; crown-fire cells 2–20 cells (600 m) and twice as often (D70).
- **Wind:** mean speed + direction sampled per episode; a slow seeded random walk around the mean (S9, every 15 min, τ 60 min, σ 15° / 15 %); one random wind shift mid-episode in 18 % of training episodes (D69).
- **Crown-fire proxy** *(✅ accepted 2026-10-14 · Should · W3 · owner A)*: surface-only Rothermel makes pine forest fires slow (fuel model 10 ≈ 7.9 ch/h ≈ 2.6 m/min), so grass and maquis dominate learning, while real Lebanese pine fires (Oct 2019) run through the crowns. Proposal: in conifer cells (pine, cedar), when wind ≥ threshold **and** moisture = very dry, switch to crown spread using **Rothermel (1991): ROS_crown ≈ 3.34 × ROS of fuel model 10** (with a 0.4 wind reduction) and raise spotting probability. Default trigger (🔴, in `configs/fire.yaml`): conifer cell **and** moisture = very dry **and** 10-m wind ≥ 7 m/s. Crown cells also get 2× spotting probability. Validation: a test that the crown head = 3.34 × the FM10 surface ROS at midflame 0.4·U20 (≈ 27.7 m/min at U10 = 10 m/s), which is ≈ 8× our sheltered FM10 surface run (midflame 0.2·U10); the earlier "3–4×" compared against FM10 at the same open wind (team D2, 2026-10-15). If it can't be finished in W3, it stays limitation **L1** (§8.1).
- **Out of scope:** rain, full crown-fire physics (initiation/transition models), smoke.

### 5.4 Units: scripted, reactive, not learning

The commander gives each unit a **sector + mode**. The unit's script then reads the environment and acts.

| Unit | Modes | Script behavior |
|---|---|---|
| 🚁 **Helicopter** ×2 | `DROP` · `REFILL` · `HOLD` | Fly to sector → **on arrival** pick the burning cell closest to the most-threatened asset, aiming slightly **ahead of the front** (threat map) and **upwind** (water drift) → drop 700 L (≈ wets 1 cell) → auto-refill when empty (fly to dip site, fill, fly back) → **auto-refuel** at base when fuel is low → **grounded at night**, returns to base |
| 👷 **Crew** ×2 (engine crew: people + truck with water tank) | `LINE` (indirect: cut firebreak along the sector edge facing the fire) · `ATTACK` (direct: **spray water** on the fire edge from the tank) · `REFILL` (drive to nearest water point and fill) · `RETREAT` | Move to sector at terrain-limited speed → `LINE` converts cells to firebreak at production rate · `ATTACK` wets burning/edge cells and drains the tank → **auto-refill** when the tank is empty (travel + fill time count) → **auto-retreat** if fire is within 2 cells (safety) → works at night |
| 🛸 **Drone** ×2 *(slots exist in the v1 contract; behavior enabled W5, Should. Until then the drone slots are masked and the seen mask is all 1s)* | `SCAN` · `HOLD` · `RETURN` | Lawnmower pattern over sector, reveals ~7×7 cells around it → battery swap when low → flies at night (thermal) |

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

**Map tensor**: `float32[C=14, W/2, W/2]` (contract v2: the W × W physics window pooled in 2 × 2 blocks of 60 m: 64 × 64 at W 128, 96 × 96 at W 192). Burning, wet, threat and the unit-position channels take the block **max** (one burning cell stays visible), the others the block **mean** (`contract.MAX_POOLED_CHANNELS`). Units still act on the full 30 m window.
| # | Channel | # | Channel |
|---|---|---|---|
| 0 | burning | 7 | slope |
| 1 | burned | 8 | value map (log-scaled) |
| 2 | wet (remaining time, 0–1) | 9 | **threat map**: est. time until fire reaches each cell (0–1, higher = sooner) |
| 3 | firebreak | 10 | helicopter positions |
| 4 | non-fuel | 11 | crew positions |
| 5 | spread potential (ROS now, normalized) | 12 | drone positions |
| 6 | elevation (normalized) | 13 | seen mask (all 1s in v1; drones in v2) |

**Status vector**: `float32[VEC_DIM]` (exact size defined in `src/contract.py`; it grows with the number of unit slots)
- time of day (sin, cos), night flag, minutes until dark (normalized)
- wind speed, wind direction (sin, cos)
- **noisy forecast** for the next hour: wind speed, direction (sin, cos)
- moisture scenario (one-hot)
- per unit (fixed slots): available flag, x, y, status one-hot (idle / traveling / working / refilling / grounded), water fraction, fuel or battery fraction, current sector, current mode

> v1 = fire fully visible. v2 (with drones) = only seen cells show fire → **POMDP**.

### 5.6 Action, outputs, reward

**Action:** `MultiDiscrete` with one **sector** (0–63) + one **mode** per unit slot. Modes per type: helicopter 3 (`DROP`, `REFILL`, `HOLD`) · crew 4 (`LINE`, `ATTACK`, `REFILL`, `RETREAT`) · drone 3 (`SCAN`, `HOLD`, `RETURN`).
- v1 (2 heli · 2 crews · 2 drones): `[64,3, 64,3, 64,4, 64,4, 64,3, 64,3]`.
- **v2 (Phase 4c, D102):** four types — helicopter · engine (the v1 crew: truck, roads only; modes `LINE` = hose lay, `ATTACK`, `REFILL`, `RETREAT`) · hand crew 3 (`LINE`, `RETREAT`, `HOLD`) · drone — in **13 fixed slots** heli ×3 · engine ×4 · hand crew ×3 · drone ×3 (D99): `[64,3]×3 + [64,4]×4 + [64,3]×3 + [64,3]×3`, vec 13 + 12·13. An episode's fleet (`--fleet`, a set's `fleet`, `scenario.fleet_sampler` or `units.fleet` = 2 · 2 · 0 · 2) fills some slots; an absent slot is masked to sector 0 + its no-op mode, its status block is zero and its action is ignored.
- **Priorities from day one:** this per-unit "where + what" action, the value map, the threat map, and the value-weighted reward are all in v1, so the commander learns what to protect first from the start. Two simultaneous fires come in W4; three in W5.
- Repeating the same order = "keep doing it" (no penalty).
- Impossible actions (e.g. `DROP` at night) are **masked** (`MaskablePPO` from `sb3-contrib`).

**`env.step(action)` returns:** `obs, reward, terminated, truncated, info`
- `info`: `burned_ha`, `value_lost`, `water_used_L`, `flight_min`, `crew_min`, `fire_out` (bool), `escaped` (bool, contract v2), per-unit status

**Reward per decision step.** Terms frozen in contract v1 (v2 adds `escape`, D74); numbers ✅ **decided 2026-10-14**, stored in `configs/reward.yaml`.

All terms are first expressed in **value units** (1 = one forest cell), then divided by **one** constant, so their relative sizes are explicit and can't silently drift:
```
loss_t = Σ value(cells newly burned)            # village 100 · cedar 50 · farm 20 · forest 1 · shrub 0.5 · grass 0.3
       + C_crew · (crews caught by fire)         # C_crew = 5,000 (= 50 village cells: people first, a crew is never worth trading)
       + c_fly  · (helicopter flight minutes)    # c_fly = 1 per heli-minute (≈ 1 forest cell; stops pointless flying, never stops a useful drop)
       − B_out  · (fire out before time limit)   # B_out = 500 (= 5 village cells: a clear bonus for finishing the job)
       + C_escape · (fire escaped the window)    # contract v2: C_escape = 10,000 (🔴 placeholder, Phase 5 calibrates)
r_t = − loss_t / V_norm                          # V_norm = 1,000
γ = 0.99 per decision step (≈ 8 h horizon)
```
Why: with the first draft (`V_norm` undefined, then set to 10 in code), a do-nothing episode returned ≈ −7,900 while the crew penalty (−10) and fire-out bonus (+5) were invisible, and one village cell cost the same as a trapped crew. With these numbers: do-nothing ≈ −79 per episode, one village cell = −0.1, a trapped crew = −5, and per-decision rewards mostly in [−5, 0], a range PPO handles well. Priority order the agent sees: crews (5,000) ≫ village cell (100) > cedar (50) > farm (20) > forest (1).

**Time limit = truncation, not termination.** When the 6 h limit hits with fire still burning, `step` must return `truncated=True, terminated=False`. Stable-Baselines3 then bootstraps from the critic's value, so the agent still "feels" the losses the fire will cause after the cutoff. Returning `terminated=True` there would teach it that unfinished fires are free. `terminated=True` only when no cell is burning.
**Never reward activity** (drops made, lines cut). The agent would farm it. Reward **outcomes** only.

**Episode ends:** `terminated` = no burning cells, **or the fire escaped** · `truncated` = 6 h limit.

**Escape (contract v2, team 2026-10-22, D74).** The task is **initial attack**: keep a new fire inside its first few km. When any cell on the window border is BURNING, the fire has escaped initial attack: `terminated=True`, the reward adds −C_escape/V_norm (it stands for everything the fire will still burn outside the window, which the simulation no longer sees; without it those losses would be free and an agent could learn to push fires out), no fire-out bonus, `info["escaped"] = True` and an `escape` event in the episode file. The escape rate is a main evaluation metric (§7). Extra fires start ≥ 20 cells from the border (`ignition.border_margin_cells`).

### 5.7 Scenario sampling (per episode)

| Variable | Range (🔴 draft) |
|---|---|
| Map tile | Random from **training tiles**; test tiles held out |
| Ignition | Burnable cell, weighted by NASA FIRMS fire history |
| Number of fires | 1 in v1 (often near a village or farm, to force priority choices) · **2 simultaneous** from W4 · **up to 3** in W5. Since D121 a setting: `ignition.n_fires` / `--fires K` / `reset(options={"n_fires": K})`, extra fires start `extra_fire_delay_min` after fire 1; default = 1 + the sampled second fire (P 0.32); `info["fires"]` reports each fire |
| Map variation | Each episode: random crop of a training tile + rotate/flip (wind rotated to match) + small seeded noise on fuel load and canopy + mild terrain warping. Prevents memorizing one map |
| Fleet | Fixed in v1 · sampled up to the max slots in Phase 2 |
| Wind | 2–12 m/s; direction from fire-season climatology; "hot dry wind" scenario like Oct 2019 |
| Moisture | very dry / dry / moderate (fire season June–Oct) |
| Start hour | training: 75 % in 08:00–18:00, 25 % other hours (🔴, team 2026-10-15); frozen test/val sets: their own day / dusk / night mix |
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
| WorldCover → fuel model | tree→timber litter/understory · shrub→shrub (maquis) · grass→grass · crop→low grass · built-up→low-spread urban-interface fuel (burnable, D6) · bare/water→non-fuel | 🟡 our mapping, verify with fuel-model guide |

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
**Protocol:** test set frozen early (target Oct 16) · every result = config + seed + git commit · every plot shows baselines next to RL.

**What "frozen test set" means:** a committed file (e.g. `configs/test_set.yaml`) listing the held-out tile(s), ignition points and seeds we will report results on. Like a final exam: the agent never trains on it, we never tune while looking at it, and Claude Code hooks block edits to it. Training and tuning use separate validation seeds on training tiles.

---

## 8. Scope under the deadline (MoSCoW)

| | Items |
|---|---|
| 🟢 **Must** | Real terrain tiles · fire engine (Rothermel table, moisture, wind) · helicopters + crews (scripts) · **crew water + refill trips** · **helicopter fuel + night grounding** (both in the v1 contract) · **value-weighted priorities (value + threat maps)** · **map variation** · **2 simultaneous fires (W4)** · baselines 1–5 · abstract MDP DP + Q-learning · PPO commander · held-out evaluation · **2.5D replay viewer** |
| 🟡 **Should** | Spotting · wind forecast + shift · crown-fire proxy (W3) · drones (POMDP) · baseline 6 (optimization) · live mode with click-to-ignite · behavior-cloning warm start · **variable fleet + unit-unavailable events** · **3 simultaneous fires** |
| 🔵 **Could** | Heavy-sim validation (ForeFire/ELMFIRE) · wind particles · satellite texture · RL helicopter pilot · more tiles · crew fatigue · reinforcements |
| ⚪ **Won't (this semester)** | Unity · decentralized multi-agent · full 3D fire · launching training from the UI · crew truck fuel · shift changes |

### 8.1 Limitations & main risks

| | |
|---|---|
| **Fuel data** | No Lebanese fire-behavior fuel map (FireLab / CNRS-L not contacted). We map public land cover (ESA WorldCover) to standard fuel models. **Stated limitation.** |
| **Parameters** | Bucket size, speeds, line rates, wet duration come from news, industry, or US tables → sensitivity analysis |
| **Water effect** | Simplified: water puts out a burning cell after 350 / 700 effective L (≈ USFS coverage level 1 / 2, optimistic for pine + maquis; sensitivity 1,050 / 1,400 L) and a WET cell only **delays** the fire (k = 30 min, sensitivity 15 / 45; D1) |
| **L1: crown fire** | Rothermel is a surface-fire model; our crown fire is a simple proxy (Rothermel 1991 rule + trigger thresholds), not a full crown-fire initiation model. Stated in the report |
| **L2: grid anisotropy** | A grid turns a no-wind circle into a polygon. With the 16 spread directions of sim-v2 (S2, 2026-10-18) it is a 16-gon of area 0.972 of the circle and every direction spreads at ≥ 0.947 of its ellipse rate (slowest: FM4 at 10 m/s; earlier reports rounded this to 0.95) (with sim-v1's 8 neighbours: an octagon, 0.90, fronts up to 7.6 % slow at 22.5°); the per-cell ROS noise smooths the rest. ROS is taken at the **target** cell only, so at fuel edges (grass → forest) the slowdown starts half a cell early (exact: d/2 · (1/ROS_src + 1/ROS_tgt)); not changed (REVIEW_ROUND2 claims 1–2) |
| **L3: very elongated fires too narrow** | Wind-driven fires with an Anderson (1983) L/B above ~4 come out too narrow: their widest point is less than 26.6° off the head, the smallest angle the 16-direction grid can spread at. Measured (`scripts/diag_fire_direction.py`): L/B within ±25 % up to ≈ 3; FM1 at 10 m/s 1.71×, FM4 at 5 m/s 1.28×, FM4 at 10 m/s 2.63× too elongated (was 3× too narrow with 8 neighbours). **Accepted as a stated limitation** (team 2026-10-21, D68): more directions or a lattice correction would cost 1–2 days and slow the simulator, before a deadline that needs training time. 3 strict-xfail tests keep it visible |
| **L5: slow fronts abandoned (smoulder rule)** | A burning cell keeps spreading at most its flaming time + 120 min (D67). Fronts slower than that are dropped: backing fire in dry timber against ≥ 2 m/s wind and calm village-to-village creep stop, where real fires can creep on for hours. Accepted by the team 2026-10-22: these fronts move a few metres per hour, so the loss in burned area is small (validation burned ha −4 % for all changes of D67), and the rule removes the 6-hour "flame rings" around villages. Measured and tested; stated in the report |
| **L6: initial attack only; fires escape the window** | The window is 3.84 km (W 128) or 5.76 km (W 192). Wind-driven runners (7–12 m/s, dry) leave any window ≤ 7.7 km within 6 h: edge reach 53 / 40 / 35 % of validation do-nothing fires at W 128 / 192 / 256 (Phase 2). We frame the task as initial attack: reaching the border = **escaped** (episode ends, C_escape). What an escaped fire burns afterwards is represented only by C_escape (placeholder, Phase 5); results are reported as escape rate + value lost inside the window |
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
| Fire physics (offline) | In-house Rothermel (1972) in NumPy, validated against Anderson (1982) (D1) · `pyretechnics` optional cross-check | Rothermel lookup table, no heavy dependency |
| RL | `gymnasium` · `stable-baselines3` + `sb3-contrib` (MaskablePPO) · PyTorch | Standard, documented |
| Optimization baseline | `scipy.optimize.linear_sum_assignment` / OR-Tools | Simple assignment |
| Tracking | TensorBoard | Free, local |
| API server | **FastAPI + WebSocket** (uvicorn), localhost | Serves maps, episodes, live runs |
| Frontend | **React + TypeScript + Tailwind CSS (Vite)** · **Three.js via React Three Fiber + drei** · uPlot for live charts | Team decision 2026-10-13. Keep per-frame sim data in refs (`useFrame`), not React state, so rendering never lags; instanced meshes for trees |
| Unreal Engine viewer | **Unreal Engine 5.8** project `unreal/WildfireSim` (plugin `WildfireCore`) = **demo and visualization only** (D59, 2026-10-18). Its sim-v1 C++ physics port (identical to Python for sim-v1) is **frozen**: no more ports, `tests/test_ue_core.py` skipped. From sim-v2 on Unreal replays Python episode files and, for the live demo, draws frames Python streams over the TCP bridge (`src/ue_bridge`, 127.0.0.1:7777). Run: `unreal/README.md` | User request 2026-10-16 (D21–D25); role narrowed by the team 2026-10-18 (D59): Python is the only simulator |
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
Positions in **meters** from the map's top-left corner. Cell index = `row * W + col` (W = the map's `size`; v1: 128). Contract v2 adds the event type `escape`.

**Episode format v2 (Phase 4g, D122; full spec `docs/audit/simv2/phase4_design.md` §4, key lists `EPISODE_*` in
`src/contract.py`).** What Python writes since 2026-11-03: top level `format_version: 2, contract_version, header, frames,
ending`. The header keeps the v1 keys above and adds `run_id, sim_version, config_hash, git_commit, map {map_id, tile_id,
split, window_cells, cell_m, tile_cells, window_origin_rc, crs, origin_utm_m, k_rot90, flip}, frame_min, decision_every_min,
max_min, weather, fleet, places {helibases, dip_sites, water_points, stations, staging}, statuses, fires` (D121). Each unit
in a frame: `id, type, x, y, status, order, path, target, water_L, fuel, reason` (+ `crew` for engines: `{x, y, on_foot,
path}` or null). `path` = the polyline the unit moved along in the minute that ends at this frame (it starts at the
previous frame's position and ends at `x, y`); the viewer draws only that (D98). Every frame has `fires` (per fire: `id,
started, burning_cells, burned_ha, out`); decision minutes add `decision {k, t, units: [{id, order, new_order, masked,
reason, target, eta_min}]}`; `ending = {t, reason: fire_out | escaped | time_limit, escape_cells, burned_ha, value_lost,
crews_caught, fires}`. `scripts/check_episode.py` checks all of it (integration CI).

---

## 11. 🤝 How we stay in sync (contract-first)

This is how multi-person full-stack teams avoid mismatches:
1. **Contract first:** §5 + §10 are the contract. Mirrored in code as `src/contract.py` and `web/src/contract.ts`.
2. **Mocks on day 1:** a fake environment + one sample episode file are committed first, so **nobody waits** on anybody.
3. **Changes:** any contract change = PR touching **both** sides + Decision Log + `CONTRACT_VERSION + 1`.
4. **GitHub:** protected `main` · one branch per feature · PR reviewed by the other person within 24 h · PRs under ~400 lines · tasks as Issues on a **GitHub Projects board** (closing a PR auto-closes its issue, so the board updates itself).
5. **Rhythm:** Monday 30-min plan · Thursday 15-min check-in · Sunday: show each other something running.
6. **Both understand everything:** reviewing each other's PRs is how. Each module gets a short `docs/how-<module>-works.md`.
7. **No silent decisions:** any decision made while coding (a new assumption, a changed number, a dropped library) gets a §16 row **in the same PR**, status `proposed`. The other person accepts or rejects it within 48 h. Details may live in `docs/knowledge/implementation-decisions.md`, but §16 is the index.
8. **One copy of the truth:** `PROJECT.md` and `CLAUDE.md` live only in the repo root. Delete or rename any older copies outside the repo (e.g. `OLD_PROJECT.md`) so nobody edits the wrong file.
9. **Tracker stays current:** whoever merges a PR ticks its tasks and adds a log entry the same day.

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
| **3** | Oct 26 – Nov 1 | PPO, helicopter only · threat map · night grounding · helicopter fuel | **Q-learning** vs DP · eval harness · FastAPI server | PPO beats baseline 3 on held-out seeds; crown-fire proxy in (A) |
| **4** | Nov 2 – 8 | PPO with crews · **2 simultaneous fires** (priority conflicts) · behavior-cloning warm start · spotting + wind shift | Live mode (click to ignite) · side-by-side view · baseline 6 (optimization) | Commander with heli + crews beats baselines 4–5 |
| **5** | Nov 9 – 15 | Drones + POMDP · Phase 2: variable fleet, unit-unavailable events, up to 3 fires · more tiles | Ablations runner · fleet picker in the viewer · P2 visuals if time | Drones work; agent handles different fleets; ablation results |
| **6** | Nov 16 – 22 | Final training runs · (Could: ForeFire validation) | Final eval tables + plots · demo build (static deploy) | **All results + demo done** |
| **7** | Nov 23 – 29 | Debug · verify · optimize · report · rehearse | same | Ready to present |

⛳ **Checkpoint end of W4:** if PPO isn't beating baselines 4–5, freeze features and spend W5–6 on reward/training fixes. Drones become Could.
⚠️ **Exams:** module 3 exam overlaps W1–W2. Plan lighter days around it.
🔁 **Revised plan (team 2026-10-21; freeze moved 2026-10-22 and 2026-10-24):** the SIM-V2 brief (`docs/audit/SIMV2_BRIEF.md`)
comes first — Phase 2 ✅ → Numba + window pick ✅ (192, 2026-10-24) → 4 → 5 → (3, 4b only if time) → 6 **sim-v2 freeze
Oct 31 – Nov 1** (every row of `docs/audit/simv2/ACCEPTANCE.md` PASS or an accepted exception) → training (learning brief).

---

## 14. Repo structure

```
Wildfire-Multi-Agent/          ← GitHub repo
├── PROJECT.md                 ← this file (full spec)
├── CLAUDE.md                  ← short rules + contract for Claude Code
├── README.md                  ← install + run
├── .claude/                   ← skills, subagents, hooks, settings for Claude Code
├── scripts/                   ← benchmark, sample episode, contract sync check, artifact inspector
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
    └── knowledge/             ← module map, assumptions.md, implementation-decisions.md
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
- [x] Speed, fire only: ≥ 1,000 physics steps/s on 128×128 — measured 1,002–1,071 (16 directions, mean 1,044; `scripts/benchmark.py`, 2026-10-22, i7-13650HX, on AC power — on battery it drops ~3×). With the optional Numba kernels (D86, 2026-10-24, 3 alternating runs each): NumPy 1,006–1,031 · Numba 1,646–1,693
- [x] Speed, full env (single process): ≥ **50 decisions/s** — measured 70.5–75.6 (mean 73.6, 2026-10-22, after the float32 ROS change); Phase 2 (one run each, escape rule on): **W 128: 69.0 ✅ · W 192: 41.8 ❌**; acceptance run 1 (2026-10-22 16:27, W 192): 31.5 ❌. **Budget at W 192 since 2026-10-24 (team, D89): ≥ 30.** Speed step (W 192, 60 val fires, 3 alternating runs each, 2026-10-24, AC + Best performance): NumPy 41.0–41.6 → Numba 53.1–53.2 (same batch); Numba + pooled threat map 50.5–63.6 vs Numba alone 45.2–47.3 (second batch); final acceptance run 59.9 ✅. **This is the only per-env budget**; any other number in the repo is superseded.
- [ ] SIM-V2 acceptance table (`scripts/acceptance.py`, `docs/audit/simv2/ACCEPTANCE.md`; all rows PASS or accepted exception by the Oct 31 – Nov 1 freeze): run 1 2026-10-22, W 192: **9 PASS / 5 FAIL** (every direction 0.947, L/B 1.28 at FM4 5 m/s, train vs val escape 63 / 40 %, 1 env 31.5, PPO 83.5) → **run 3 2026-10-24, W 192 (`1c0d515`): 11 PASS · 2 ACCEPTED EXCEPTION (0.947, 1.28) · 1 FAIL** (train vs val do-nothing escape 63 / 40 %; 1 env 59.9, PPO 93.3)
- [ ] Speed, training throughput: ≥ **300 decisions/s aggregate**, **measured with the PPO smoke test since 2026-10-22 (team)** (`scripts/ppo_smoke.py`, incl. learning; target for now ≥ 150, pass ≥ 73.5). Phase 2 (2026-10-22, i7-13650HX + RTX 4050, compact obs, 4 learner threads, 14 workers, n_steps 512, interleaved runs): **W 128 / obs 64: 136.3 dec/s (2 M ≈ 4.1 h) ✅ pass, ❌ target · W 192 / obs 96: 74.9 dec/s (2 M ≈ 7.4 h)**. Phase S (W 128, obs 128², defaults): 73.5. Acceptance run 1 (W 192, 20k): 83.5. ~~SIM-V2 acceptance: ≥ 100 at the picked window~~ (team 2026-10-22) → **budget at W 192: ≥ 75** (team 2026-10-24, D89: training time accepted, overnight runs on several machines). Speed step (W 192, same settings, 3 alternating 20k runs each, 2026-10-24): NumPy 71.5–76.3 (mean 74.6) vs Numba 59.6–85.0 (75.7) in batch 1; Numba 81.6–85.7 (83.5) vs Numba + pooled threat 88.9–94.0 (92.3) in batch 2; final acceptance run 93.3 ✅ (2 M ≈ 6.0 h). The process-pool `benchmark.py` is the env ceiling only: W 128 264.9 / 379.5, W 192 143.8 / 195.1 (slowest / busy worker).

---

## 16. 📌 Decision log (newest first)

| Date | Decision | Why | Status |
|---|---|---|---|
| 2026-11-08 | **Faster env reset (D137, Batch 1 Step 0), Charbel + Claude.** Speed bisect `4683d75` → `92bf81f`: the full env fell 42 → 13–24 decisions/s (laptop drift ±50 % between runs; interleaved runs and a profile decide). Cause: the reset grew from 0.22 s to 1.33 s, mostly `roads.window_roads` (#46, D123), which clipped every OSM segment of the 11.5 km tile in a Python loop at every reset; plus 4d/4e (#45: 4 road engines, ~+24 % per step). Fix: all segments clipped at once (same Liang-Barsky arithmetic, same `allclose` joining rule: identical output on 264 window/rot/flip cases, 8× faster) and `attach_roads` keeps each tile's road lines + raster per process (read-only). Same episode hash on 6 val runs. Interleaved A/B, 30 val scenarios, W 192, 1 worker, AC, Balanced: main 24.1 / 19.3, fix 34.4 / 29.3 decisions/s (+47 %). The recorder is not the cause (`record=False` by default already). | Charbel 2026-11-08: training needs ≥ 30 decisions/s | proposed |
| 2026-11-08 | **Engine hose, honest reach + crew safety (D136, Batch 1 Step 2 final), Charbel + Claude.** The hose stays truck-side (the 30 m on-foot nozzle model is dropped; branch `fix/hose-reach` kept as an archive) but: reach **90 m straight line** truck road cell → sprayed cell (`units.crew.hose_reach_m` 🔴; was a 3-cell square = up to 127 m); **3 min set-up per new nozzle position** (`hose_setup_min` 🔴, replaces `setup_min` 2); the crew stands at the nozzle (next to the sprayed cell, in the black or ≥ `retreat_arrival_min` from the fire) and is recorded there (`crew` + reason `hose_setup` / `hose`; no format change). Safety fixes from the WIP: crew gets off the minute after boarding at the earliest (now also not after the truck drove that minute); local fire-arrival estimate from the fire physics for crews on foot and parked trucks (`local_arrival_margin_cells` 40); walks back through the black / away from the fire when possible; truck escape point reachable by an open road (else the reachable road cell farthest from the fire, else shelter in the black); early regroup when the fire closes in on the truck. Three more, found by tracing the crews caught on the demo fires: the truck never leaves its crew (the WIP fallback 'crew walks away alone, truck drives clear' caused 2 catches on Akkar), a trapped truck drives as far as the open road allows (it stayed put: 1 catch on Chouf), a crew next to its threatened truck gets in and drives out (it walked off: 1 catch on Akkar). Measured (4 demo fires × nearest, Step 1 → Step 2 final): 0 crews caught on all 4 (was 0; 3 caught before the 3 extra fixes), trucks 0 min off the road, 0 over the speed cap, longest crew walk 57 m/min; but engine sprays 493 → 81 (Chouf), cells put out by engines 76 → 7, burned 167 → 337 / 186 → 510 / 22 → 41 ha (Chouf / Akkar / Bentael; Bank_28 escapes at 217 instead of 331 min). Cause: with the truck's 2-cell safety zone, the 90 m circle leaves only the 4 cells exactly 3 straight for direct attack (the 3-cell square had 24): not tuned back (Charbel), decision open (batch1 report §4). | Charbel 2026-11-08 review: keep the truck-side hose, cap it honestly, record crew + hose, keep the safety fixes, do not tune effectiveness back up | proposed |
| 2026-11-08 | **Water control (D135, Batch 1 Step 1), Charbel + Claude.** (1) A BURNING cell put out by water (`water_applied ≥ extinguish_L`) becomes **BURNED for good** (fuel used up), `FireGrid.extinguished` + an `extinguish` event `{x, y, cell, unit}` (contract v2 amendment: `EVENT_TYPES` + `extinguish`, format version stays 2, as `escape`; the frozen viewer ignores it until Batch 2). The old put-out → WET → UNBURNED path is gone. (2) Pre-wetting: `wet.duration_min` 30 → **90** 🔴 (sensitivity 45/135), `wet.fade_fraction` **1/3** 🔴: no spread into a fully wet cell, then the rate into it fades in linearly (NumPy + Numba, identical). (3) Embers never light BURNED or WET cells (already so; tested). (4) **D1 revised** (Charbel 2026-11-08): a burning cell next to a WET cell smoulders only while it could still reach it (wet time left + d/ROS) within flaming + `max_front_wait_min` (120), the Phase 1b target-fuel rule — no new number; otherwise it burns out and the wetted cell holds. Measured, 4 demo fires × nearest: put-out reignition 89–100 % → 0 %, pre-wetted cells burning later 62–94 % → 8–84 %, burned area 310→175 / 417→186 / 721→638 / 34→24 ha; with D1 revised: pre-wetted cells burning later Chouf 84 → 20 %, Bentael 43 → 36 %, burned 175 → 167 / 24 → 22 ha, 0 crews caught; do-nothing unchanged | Charbel 2026-11-08: water only delayed the fire (realism check §5), so no policy could contain it | ✅ team (Charbel review 2026-11-08) |
| 2026-11-08 | **Vendored design / testing skills (D134), Charbel + Claude.** Third-party Claude skills copied unchanged into `.claude/skills/` after review (no executables): emilkowalski/skills (9 web motion/UI skills, MIT), pbakaus/impeccable (SKILL.md + reference, Apache-2.0, launcher binary left out), Leonxlnx/taste-skill (SKILL.md + references, MIT, **for `site/` only**), anthropics/skills `webapp-testing` + `frontend-design` (Apache-2.0); provenance + commits in `.claude/skills/VENDORED.md`. Project rules (D98, hard rules) win over their advice | the viewer plan (realism_check_2026-11-08.md §10–§11) needs motion/UI review and Playwright checks | ✅ team (Charbel, 2026-11-08) |
| 2026-11-03 | **Crews walk the last metres to the truck (D133), Antonios + Claude.** `Engine._board` (`src/units/engine.py`): a crew within 1.5 cells of its truck used to be snapped onto it at once; it now walks the rest in a straight line at walking speed with what is left of the minute and boards when it gets there (next minute if needed). `tests/test_engine_roads.py`: a truck counts as on the road when its cell or a neighbouring cell is drivable, because since D123 it follows the OpenStreetMap line between two diagonal road cells and may cross the corner of a cell the raster left out. | CI: crews moved up to 79.5 m in one minute (walk cap 60 m) when boarding, and one truck minute (t = 31, `val_bentael_01_07`) lay on such a corner cell. Behaviour change: boarding can take one more minute; no config number changed. Full pytest passes. | proposed |
| 2026-11-03 | **Simulator console layout and look (D132, viewer only; supersedes D112 for the viewer), Antonios + Claude.** Layout (`Shell.tsx`): top bar (wordmark · episode · Replay/Live · simulated time span · View · Help); the 3D/2D view with its **dock** under it (transport + timeline, then foldable cards: damage over time, rate of spread, elevation profile, key events / water log); a full-height **sidebar** with tabs **Command** (situation, roster, decision log; default), **Incident** (overview, weather & fire behaviour, about) and **Layers** (3D / 2D, the layer switches, moved out of the menu, now **View**: quality, relief, theme). Look (`index.css`): dark operations-console palette by default, a cool light variant (`data-theme`, View → Theme, saved per browser, `?theme=`), Inter only (no serif), tabular figures, uppercase section labels, 4–8 px corners; legend starts folded; legend land colours updated to the D128 palette. | The website look (ivory, clay, serif) read as a web page, not a simulator; the team asked for a professional simulator console. The site copy at `/simulator/` now differs from the site's own look on purpose. Same data, same tests (selectors unchanged; Command is the default tab). | proposed |
| 2026-11-03 | **Analysis panel + wind streamlines (D131, viewer only), Antonios + Claude.** `Analysis.tsx` in the side panel: key events from the recorded frames (ignition, fastest hour of growth, first 3 spot fires, wind shifts, first drop, crews caught, escape, end; click = seek), rate of spread (burned ha 10 min apart × 6, ha/h), elevation profile of the followed unit (ground under its recorded positions vs distance), water log (latest 6 drops / hose streams). `WindFlow.tsx` (Display → Wind, `?wind=1`): 320 streaks drifting with the recorded wind of the frame at 🔴 60× its speed (readable), slight meander, 25 m above the ground. | Reference video's charts / events / wind layer, from recorded data only. Wind layer cost ≈ 0 (53 vs 56 FPS playing, RTX 3050, 2026-11-03). | proposed |
| 2026-11-03 | **2D topographic map mode (D130, viewer only), Antonios + Claude.** 2D/3D switch (and `?map=2d`): one shader patch on every ground material (`lib/mapMode.ts` `topoPatch`): paper / light-green woodland / water, fixed NW hillshade from the surface normal, contours every 🔴 20 m (heavy every 100 m, `fwidth`, one pixel at any zoom), 1 km grid in episode metres (no lat/long in the map files), burned ground orange and flaming red; tone mapping and bloom off, trees / houses / flames hidden, camera straight down, north up, rotation locked. | Reference video's 2D map; same meshes, no second map renderer. 64–82 FPS (0.9 M triangles), RTX 3050, 2026-11-03. | proposed |
| 2026-11-03 | **Sensor view + ride-along cameras (D129, viewer only), Antonios + Claude.** Following an aircraft shows its EO/IR camera picture-in-picture (`SensorView.tsx`): aimed at the centre of its recorded ordered sector, rendered into a half-float target every 🔴 4th frame (1.5 px per CSS px, 7 km far plane, no shadow-map update, own unit hidden), pasted into a corner; IR = brightness mapped to an ironbow palette (🔴 approximation, not a heat model: smouldering ground shows cool). Map symbols moved to render layer 1, which the sensor camera does not see. Orbit / Chase / Cockpit (Cab) buttons on the Following chip (`bus.view`, `?ride=`, `?sensor=`), telemetry card (speed from the recorded track, height AGL, heading, distance to target; `lib/selection.ts`). The Following chip now also appears when paused (App re-checks the followed unit at 4 Hz). Drones are masked in the current demo episodes (`drones_enabled: false`), so the sensor shows on helicopters (belly EO/IR, standard on firefighting helicopters) and on drones once enabled. | Reference video's drone camera and ride-along; recorded data only. Sensor ≈ −10 % FPS in a heavy view (32 vs 36 FPS, 64 M triangles), RTX 3050, 2026-11-03. | proposed |
| 2026-11-03 | **Incident-map look: relief shading, dry palette, fire history overlay (D128, viewer only), Antonios + Claude.** Target = the team's reference video (terrain-first incident viewer). Ground texture: relief light baked per cell from the DEM (rise of the surroundings at 🔴 30/90/240 m, strength 1.7, clamp 0.62–1.12: gullies darker, crests lighter) + dark bush dots on open ground (🔴 one candidate per 6 m, 50 % maquis · 12 % grass · 6 % bare · 4 % crops); land-cover colours warmed to a dry Lebanese summer (legend follows). `FireHistory.tsx`: hourly perimeter isochrones by marching squares on the recorded ignition minute of each cell (lines < 🔴 250 m or < 15 % of the hour's longest dropped: unburned islands), clock-time labels at the head, spread path ignition → head of each hour with arrowheads, ignition / new-ignition markers (lit ≥ 🔴 150 m from any earlier cell), peak labels from the DEM (highest within 360 m and ≥ 80 m above its surroundings; no names). Cursor readout adds slope and aspect. Display menu: "Fire history" and "Peaks" switches. | Everything is computed from recorded frames and the map file; no format, contract or physics change. Not done from the video (no data): air tankers, dozers, retardant, place names, lat/long. 86–93 FPS High (RTX 3050), 2026-11-03. | proposed |
| 2026-11-03 | **Viewer realism pass: vehicles, houses, roads, routes (D127, viewer only), Antonios + Claude.** New `web/src/components/UnitModels.tsx` (primitives, no model files): lathe-turned helicopter fuselage with glazing, cowling, exhaust, swept fin, stabiliser, 4 blades that droop at rest, painted tips, tail rotor, tubular skids, nav lights (red left / green right), beacon + strobe, bell-shaped Bambi bucket with cables hanging plumb (bucket bottom still 13.5 m below the origin); 4×4 wildland engine with rounded cab, windscreen, grille, bumper, mirrors, headlights (beams at night), roll-up doors, hose reel, roof rails, wheels that turn with the recorded distance driven and front wheels that steer (bicycle model). Shared vehicle materials + a sky reflection map (`web/src/lib/vehicleLook.ts`, PMREM, rebuilt 🔴 6 times between night and day). `UnitFx.tsx`: the followed unit's **recorded** route draped on the ground (solid behind, dashed ahead; never computed by the viewer, D98), rotor downwash dust below 🔴 35 m, dust behind engines on dirt tracks / off-road, soft contact shadows. Houses: parapets, rooftop water tanks (1–3 on flat roofs) and solar water heaters (🔴 55 %), balconies on upper floors, true hip roofs with tile texture, Lebanese facade texture (ashlar, door, shutters, arched triple window). Roads: per-class surface textures laid along the road (main: edge lines + 🔴 3 m centre dash every 12 m; tracks: wheel ruts), gravel shoulders 🔴 1.0 / 0.5 m on paved roads. Camera: zooming no longer stops following a unit (only a press on the map does). Screen-space AO (GTAO/SSAO) considered and **not** used: both draw the scene a second time and the GPU is geometry-bound (quality.ts, Phase 7). | Vehicles were sphere/box assemblies and roads flat colour strips; up close the demo did not look like the real equipment or Lebanese villages. Everything is visual: no file format, contract or physics change; measured on the RTX 3050 laptop, High: 86–102 FPS overview / close-ups after the world streamed in (2026-11-03). | proposed |
| 2026-11-03 | **Daytime demo episodes: fixed start hour (D126), Antonios + Claude.** `WildfireEnv.reset(options={"start_hour": h})` replaces the sampled start hour after sampling (same seed → same tile, fire, wind; refused with a frozen `spec`). `scripts/make_sample_episode.py`: `DEMO_TILES` carries an hour per scenario (chouf 10 · akkar 11 · bank_28 9 · bentael 12 h), `--start-hour` for single runs; the runs index records `start_hour`. | Since D121 removed the second-fire draw, the demo seeds' random stream shifted and every demo episode started at ~22 h with all helicopters grounded. Training and the frozen sets are unchanged. | proposed |
| 2026-11-03 | **Interactive dip-site water, bucket in the water, MSAA with glow (D125, viewer only), Antonios + Claude.** Modelled on the `threejs-water` submodule (GPU heightfield after Evan Wallace's WebGL Water), in SI units: `web/src/lib/waterSim.ts` solves ∂²h/∂t² = c²∇²(h + p/ρg) on a 160 m patch (384², 0.42 m cells, dt 1/60 s) at each dip site. Forcing: rotor downwash by momentum theory (thrust = weight 4,500 kg · g spread over a disc widening 0.1 m/m with height, wall jet U = √(T/ρπR²) as a local wind → radial chop, spray above 11 m/s) and the Bambi bucket's water column (Archimedes). Helicopter dip hover 18 → 12 m so the bucket bottom is 1.5 m under the water (it hung 4.5 m above it). Bloom composer renders into a 4× MSAA target (the `physics-playground` submodule uses SMAA for the same reason). Fake ripple rings removed. | The water surface reacted to nothing; the bucket never touched the water; glow on lost antialiasing. The physics never sees any of it. | proposed |
| 2026-11-03 | **Episode format v2 written by Python; the viewer draws only what was recorded (D122, Phase 4g), Antonios + Claude.** Contract v2 addition (`CONTRACT_VERSION` stays 2, as D102/D120): `EPISODE_FORMAT_VERSION = 2`, `EPISODE_TOP_KEYS` (+ `format_version`, `ending`), `EPISODE_HEADER_KEYS` (v1 keys + the D100 header + `fires`), `EPISODE_FRAME_KEYS` (+ `fires`), `EPISODE_FRAME_OPTIONAL_KEYS` (`decision`), `EPISODE_UNIT_KEYS`, `EPISODE_ENDING_REASONS`; v1 lists kept as `*_V1` for the frozen C++ core. Units keep a per-minute `trail` (`start_minute`, `mark` after every move, `back_to` when the safety zone undoes a move) → `path`; engines keep the crew's walk → `crew.path` (also the walk back in the minute the crew boards, `on_foot: false`); `report()` gives a reason code read from the unit's state (`turnout`, `intercept`, `attack_front`, `drop`, `fill_bucket`, `refuel`, `night`, `low_fuel`, `no_target`, `standby`, `to_line`, `cut_line`, `spray`, `crew_walking`, `held_by_fire`, `refill`, `retreat`, `to_staging`, ...), the aim point and (helicopters) the ETA; `decision` per decision minute (also `info["decision"]`); `ending`. `water` → `water_L` in the file (info keeps `water`). Viewer: the truck A* router and the road graph (D111) and the "engine > 15 m from a road = crew on foot" guess (D109/D111) are deleted; trucks follow the recorded road cells laid onto the drawn road (nearest drivable OSM point ≤ 22 m 🔴), aircraft a Catmull-Rom curve through the recorded points, crews their recorded walk; the Hermite timing inside a minute (D111) stays. Several fires: one label per fire + a Fires list (D121). Demo data re-recorded. | D98 (draw only Python's paths) was not met: the viewer re-routed trucks and guessed crews, which can show what the simulation never did (handoff 2026-11-03 §3). Straight lines between minute samples looked wrong (reverted 2026-10-30) because only one point per minute was recorded; the recorded per-minute path fixes that. Same speed (11.5 vs 10.3 decisions/s on main, 12 val scenarios, this laptop without Numba, 2026-11-03). | proposed |
| 2026-11-03 | **Several fires in one episode (D121), Antonios + Claude.** The number of fires is a setting: `ignition.n_fires` (config), `WildfireEnv(n_fires=K)`, `reset(options={"n_fires": K})`, `--fires K` on `make_sample_episode.py` / `ppo_smoke.py`. Fire 1 is the window centre at minute 0; every extra fire keeps ≥ 20 cells from the others and from the border (as before) and starts `ignition.extra_fire_delay_min` after fire 1 (default `[0]` = all at once 🔴). Extra fires asked for on purpose are placed with their own generator (`default_rng([variation_seed, 6])`), so a seed keeps its weather, hour, fleet and turnout with 1, 2 or 3 fires. New `src/env/fires.py` labels every burning/burned cell with its fire (nearest labelled cell within 2 cells, chained; spot fires → nearest labelled cell); `info["fires"]` = per fire `id, row, col, x, y, start_min, started, burning_cells, burned_ha, out`; `ignite` events carry `fire`. Unchanged: default sampling (1 fire + the sampled second fire at 0.32), the frozen sets, obs, action, reward, escape (any fire on the border), fire-out (all fires out, none pending). Staging stays upwind of fire 1 🔴. Demo set gains a 3-fire scenario (bank_28 s13). | Roadmap W4/W5 (2 then up to 3 simultaneous fires, §5.7); evaluation and the viewer must tell the fires apart; the label rule costs < 5 % of a minute (measured 2026-11-03). | proposed |
| 2026-11-03 | **Phase 4e minimum: statuses, orders persist, interception (D120), Charbel + Claude.** Contract v2 amendment (`CONTRACT_VERSION` stays 2, as for D102; frozen viewer/C++ keep the 5 v1 names): `UnitStatus` appends `WAITING` (order it cannot do now), `REFUELING` (helicopter at base, was REFILLING), `CAUGHT` (was GROUNDED); `vec` 169 → 208; episode header lists `statuses`. RETREATING not in the minimum. Interception from the arrival map ((1 − threat) × 360 min, minus the minutes since the decision): helicopters drop on the unburned sector cell the fire reaches soonest but not before their ETA (via the dip if empty), ties within 🔴 `intercept_tie_min` 5 → most valuable, then nearest; re-picked every minute. Engines: same rule with ETA = straight distance at 🔴 `intercept_drive_kmh` 20 + 🔴 `setup_min` 2, nearest among ties, kept while valid; in reach the hose first hits burning cells (direct attack), else pre-wets the target; LINE skips cells the fire reaches before the crew can cut them. Arrival safety: crews on foot and trucks retreat when the fire reaches their cell within 🔴 `retreat_arrival_min` 10; trucks never park on such a cell. | D100, D106 (interception a must); the 2-cell rule alone let 4 of 4 line crews be caught on an escaping fire (4d audit; 1 with this rule); drops on unburned cells ahead of the front 98 % on the audit fires (`phase4_progress.md` §4) | proposed |
| 2026-11-03 | **Phase 4d: engines on roads, crews on foot, fleet 3 · 4 · 0 · 3 (D119), Charbel + Claude.** Engines drive only on the OSM road graph (`src/units/engine.py`, `roaddrive.py`, `roadgraph.py`): quickest route, re-planned when a cell on it gets blocked (cells within the fire's safety radius; only burning cells when escaping), park at the nearest reachable road cell; off-map legs straight at 🔴 `roads.offmap_speed_kmh` 40. ATTACK = hose from the road (park within `hose_reach_cells` 3, else wait at the nearest reachable road cell). LINE = the crew walks (new `crew.walking` router = the hand-crew walk rules, × Tobler) over passable cells within 🔴 `crew.max_walk_m` 500 of the parked truck, cuts at the v1 rates, walks back; frames get `crew` {x, y, on_foot}. No stacking: shared park / target / line claims, 🔴 `park_gap_cells` 2, 🔴 `target_gap_cells` 4. Station + staging snap to the main road piece, engine water points to their nearest road cell; road gaps of up to 🔴 `roads.bridge_gap_cells` 2 empty cells are joined (rasterisation breaks: chouf_01 window had 13 pieces). D100 §3 numbers in: tank 3,000 L 🟡, refill 3 min + 500 L/min 🔴, helicopter turnout 15–30 min 🔴. **Default fleet = D103 and also `units.fleet_override: "3,4,0,3"`, so the frozen val/test sets' v1 fleets (2 · 2 · 2) are replaced** (baselines before/after 4d are not comparable one to one). Fix: `order_changed` never reset, so repeated orders restarted their job. | D100 (accepted), D103; PHASE4_GUIDE §3.3; audit on 3 val fires: 0 engine minutes off road, 0 crew minutes on impassable cells, 0 stacked parked engines, 0 over speed cap (`phase4_progress.md` §3) | proposed |
| 2026-10-31 | **`SECURITY.md` + env files ignored (D118), Antonios + Claude.** Root `SECURITY.md`: only `main` (and the images built from it) is supported, version tags are frozen and never patched; reports by email to the maintainers (GitHub private vulnerability reporting needs a public repo); 🟡 acknowledgment within 3 days, assessment within 1 week; per-component protections (site API read-only + security headers, static viewer, safe YAML/NumPy loading, checkpoints are pickles, non-root images, least-privilege workflows, pip-audit/npm audit); scope. `.gitignore` and `.dockerignore` now exclude `.env`, `.env.*` and `.dev.vars` (`.env.example` stays allowed) | The repo had no security policy, and its rule "never commit `.env`" was not enforced: no env file was ignored by git or by the image builds | 🟡 proposed — Charbel to confirm the contacts and the response times |
| 2026-10-31 | **`CONTRIBUTING.md` + issue templates (D117), Antonios + Claude.** Root `CONTRIBUTING.md` (structure from a sample guide, content from this repo): issues from anyone, code from the two team members (outside PRs after an issue, graded project); architecture, tracks, setup, "complete one change" steps, checks per kind of change, CI workflow table, PR rules and title convention, AI-assisted development (every line must be explainable), coding standards, contract, generated files, adding tiles/baselines, changing numbers/physics, bug and feature reports. New `.github/ISSUE_TEMPLATE/bug_report.md` and `feature_request.md`, which the guide links to | Newcomers and reviewers had to piece the workflow together from `CLAUDE.md`, skills and the user guide; GitHub shows the guide on new issues and PRs | 🟡 proposed — Charbel to confirm |
| 2026-10-31 | **`CODE_OF_CONDUCT.md` (D116), Antonios + Claude.** Root `CODE_OF_CONDUCT.md`: the Contributor Covenant 2.1 adapted to the project (scope adds code review, the tracker, the site and presentations). Reports about a person go privately to the maintainers (Antonios by email, or Charbel), not to a public issue; a report about a maintainer goes to the other maintainer or the course instructor | GitHub shows it in the repo's community profile; the repo had no conduct rules or a place to report problems | 🟡 proposed — Charbel to confirm the enforcement contacts and add his own |
| 2026-10-31 | **Simulator Job asks for 500m CPU instead of 1 (D115), Antonios + Claude.** `deploy/k8s/base/sim-job.yaml` request 🟡 `cpu: 500m` (no CPU limit, so the episode still uses every free core); `containers.yml` fails within ~30 s with the scheduler's message if the sim pod is `Unschedulable` and prints the pod phase every minute. | Containers run #12 failed: on a 2-vCPU GitHub runner (private repo) kind's own pods reserve ~0.95 CPU and site ×2 + viewer 0.12, so a 1-CPU pod stayed `Pending` until the 15-min timeout and nothing was published. The episode itself takes 23 s on 2 CPUs (local Docker, 2026-10-31) | proposed |
| 2026-10-31 | **Docs follow every change (D114), Antonios + Claude.** New hard rule 9 in `CLAUDE.md` and skill `/docs-sync` (`.claude/skills/docs-sync/SKILL.md`): any change updates, in the same PR, every Markdown file that describes it, not only `README.md` (`docs/how-*-works.md`, `USER_GUIDE`, `ARCHITECTURE`, `START_HERE`, `docs/knowledge/`, nested `CLAUDE.md`, `site/README.md`, skills, work log), plus screenshots and their captions; the skill maps each area of the code to its docs. `/session-ritual` runs it at close. History files (§16 rows, JOURNAL, WORKLOG lines, audits, old release notes) are appended to, never rewritten. First use: README + site/README for viewer v2 and the site's UI, screenshots retaken. | User request: the docs drifted (README screenshots and site images still showed the 2026-10-16 viewer; USER_GUIDE named the wrong dev port) because only README.md was being updated | proposed |
| 2026-10-30 | **Container images + Kubernetes + GitHub Packages (D113), Antonios + Claude.** Three Docker images of the current software, built from the repo root: `wildfire-sim` (`docker/sim.Dockerfile`: Python 3.11 slim, `uv sync --locked --no-dev --extra speed`, `src/` `configs/` `data/` `scripts/`; no PyTorch, no rasterio; default command records + checks one chouf_01 episode), `wildfire-viewer` (`docker/viewer.Dockerfile`: `npm ci` + `npm run build` of `web/`, served by nginx-unprivileged on 8080 with the site's security headers), `wildfire-site` (`docker/site.Dockerfile`: `npm run build` of `site/` incl. the viewer at `/simulator/`, Express on 8080). Two-stage builds, numeric non-root users, lockfile-first layers, one root `.dockerignore`. `compose.yaml` runs them on one machine. `deploy/k8s/` (kustomize): namespace `wildfire` with Pod Security `restricted`, Deployments + Services for site (2 replicas) and viewer, a Job for the simulator, health probes, 🟡 resource sizes, pull secret `ghcr-pull`; overlay `local` for self-built images. New workflow `containers.yml`: build → test the same images in a kind cluster → publish them to GitHub Packages `ghcr.io/ajsaliba/wildfire-{sim,viewer,site}` (tags `latest`/`main`, `sha-…`, branch on `chore/containers*`, version from `python-sim-v*` / `web-viewer-v*` tags; never from PRs). Dependabot bumps the base images monthly. Physics, configs, contract and results unchanged. | User request: package the current software with Docker and Kubernetes and publish the packages on GitHub; one command to run any part without the uv/npm setup | proposed |
| 2026-10-30 | **Viewer looks like the project website (D112), Antonios + Claude.** The web viewer's dark "ops" theme (near-black panels, orange `ember` accent, gradient flame badge, Google Fonts Inter + JetBrains Mono) is replaced by the site's design tokens (`web/src/index.css` = `site/client/src/index.css` values: ivory / ink / beige panels, clay accent, Source Serif 4 headings and big numbers, Inter text), **light or dark from the OS setting** like the site, the site's mark (clay flame on a containment line, same favicon) and wordmark "Wildfire RL", the site's button styles (outlined `btn`, solid-ink `btn-primary`, ink play button), a header laid out like the site's, side-panel figures like the site's StatGrid. Fonts are self-hosted from npm (`@fontsource-variable/*`, same pins as `site/`), so the viewer loads nothing from other sites in either build mode. Viewer adds status tokens (success / danger / warning / info) and two chart tokens; the chart reads them at run time. The 3D scene, its colours and the legend swatches do not change. Page title "Wildfire RL · Live viewer" (was "Wildfire Commander · Replay"). | User request: the simulator's UI/UX should match the site and look more professional (buttons, same logo, layout). Viewer only: no physics, episode-file or contract change | proposed |
| 2026-10-30 | **Viewer unit motion on the road graph (D111), Antonios + Claude.** Fire engines drive on the OpenStreetMap road network itself: A* over the road polylines (nodes = vertices, OSM junctions shared; cost = time at 40 / 25 / 15 km/h, footpaths and burning roads closed; start/goal join by ≤ 300 m off-road legs at 6 km/h, a fully off-road route competes), routed per trip (moving minutes between two stops), so the truck lies on the road's centre line. The truck stays on the road and its crew walks out (as D103 intends, before 4d/4g record it): a recorded engine position > 15 m from a road is the crew on foot, the truck parks at the nearest road point ≤ 800 m and waits there. Every unit moves along one continuous path with smooth speed (cubic Hermite in arc length, speed shared across minutes, 0 at stops and turn-backs), still passing the recorded minute positions (aircraft exactly; trucks at stops and trip ends). Trucks: heading from rear to front axle, stacked trucks queue along the road, a minute > 40 km/h borrows still minutes. Aircraft pitch with acceleration. Measured on the 8 real demo episodes: trucks on a road centre line 96–100 % of the time, top speed 9–49 km/h (was: road cells anchored per 30 m cell, sideways stacking off the road, speed jumps every minute). Found, not fixed (sim): on some drop minutes Python records the drop up to 2.2 km from the helicopter, so drop + return in one minute needs 210–335 km/h. | User request (crew/heli motion not realistic; trucks in the middle of the road, following it, with a path-finding algorithm). Viewer only: the physics, the episode file and the contract do not change; numbers 🔴 in `assumptions.md` | proposed |
| 2026-10-30 | **Viewer v2 (D109), Antonios + Claude.** The web viewer reads episode format v2 (`phase4_design.md` §4) and today's files through one loader (`web/src/lib/episode.ts`). Unit motion between the 1-minute samples stays the viewer's (truck routing on roads, Catmull-Rom aircraft curves, flight heights, refill parking, side-by-side offsets): removing it (drawing straight segments, then simulator-recorded paths, D110) broke the look and was reverted the same day at the user's request. Engine crews on foot drawn from `crew`; 9 statuses from `header.statuses`; decision log from `frame.decision` (older files: recorded orders + NEW flag only, labelled); ending card + banner from `ending` (older files: from the `escape` event / last burning count, labelled); data credits in Help. `engine` drawn as the viewer's `crew` type (renamed in the loader). | VIEWER_V2_GUIDE; the guide's "draw only the recorded `path`, delete the truck routing" item is NOT done (see the decision text) | proposed |
| 2026-10-30 | **Viewer demo maps = today's simulator (D108), Antonios + Claude.** The sim-v1 demo data in `web/public/data/` (128-cell windows on 256² tiles, one placeholder helibase/dip site shared by three tiles) is deleted and re-recorded by `make_sample_episode.py` with sim-v2: window 192 on the 384² tiles, real OSM roads, real helibase, dip sites and roadside water points (D101). New demo seeds (picked from 3–17, daytime, different endings): chouf_01 s13, akkar_01 s8, bank_28 s13, bentael_01 s7. The viewer reads contract v1 **and** v2 episodes and takes the window size from the map file (no 128 left in the logic); `engine` is drawn as the v1 `crew` type (renamed in the loader). `save_recording` writes **every** dip site and water point (the old cut at 20 / 50 could hide the off-map sea/reservoirs; bank_28 has 66 water points) plus `places` (names) so the viewer labels real places. Direction-check ignition at the window centre (was (64, 64)). Phase 0 physics fixture kept as `tests/fixtures/phase0_..._header.json`. | Old maps showed a simulator we no longer have and invented places; the VIEWER_V2_GUIDE checklist (window size, places from the files). Viewer still draws v1-style tracks (own truck routing) until the rest of viewer v2 | proposed |
| 2026-10-30 | **Data in git (D107), team 2026-10-30.** All 65 tiles (`data/maps/<tile>/meta.json` + `static.npz`, 384² or the D91 bank sizes) and all 65 OSM road caches (`data/roads/<tile>.json.gz`) are committed: 53.4 MB in total, largest file 0.67 MB (GitHub limit 100 MB, so no Git LFS). `.gitignore` exceptions removed (only `fetch_progress.log` stays local). Attribution: OpenStreetMap (ODbL), Copernicus DEM GLO-30, ESA WorldCover in README + USER_GUIDE | A teammate or the viewer gets every tile with `git pull`; no data release or download script to keep in sync | ✅ team 2026-10-30 |
| 2026-10-30 | **Phase 4 scope and units, team 2026-10-30 (D106).** (a) **Interception is a MUST** for helicopters and engines (aim where the fire will be at ETA + setup); "helicopter intercept stays value × threat" is removed from the cut-if-late list. (b) **Drones = visible scouts:** they follow the fire front inside their assigned sector (prefer the head), battery swaps at the base, no interception, **no change to what the agent observes** (full observability stays). (c) 4e–4h at the **minimum**; freeze target **Nov 1–2 (max Nov 6)**. (d) Training owners (Q-learning + PPO, baselines 4–5) decided after the freeze. Unnamed OSM water bodies: **not added** | Realistic behaviour where it matters to the demo and the agent; partial observability is out of scope before the freeze | ✅ team 2026-10-30 |
| 2026-10-30 | **Phase 5 direction (D105), team 2026-10-30.** Weather = an **average day of spring / summer / fall** (no winter, no extreme sampling); difficulty **medium, fixed**; loophole tests (policies that exploit the reward or the escape rule). Numbers in Phase 5 | A defensible, learnable setting; extremes and curricula are not needed for the course question | ✅ team 2026-10-30 (numbers in Phase 5) |
| 2026-10-30 | **Escape ending (D104), team 2026-10-30.** Escape stays **`terminated=True`** (never truncated) with a penalty **scaled to the typical loss of an escaped fire** (replaces the C_escape 10,000 placeholder); the rule gets **sturdier**: several BURNING border cells for **≥ 10 min** (today: 1 border cell, at once). The 6 h limit stays **`truncated=True`**. k, band and penalty measured in Phase 5 | A single ember on the edge should not end an episode; an escaped fire's cost must reflect what it really burns | ✅ team 2026-10-30 (numbers in Phase 5) |
| 2026-10-30 | **Fixed fleet (D103), team 2026-10-30.** The fleet is fixed at **3 helicopters · 4 engines · 3 drones**. Each engine (truck) carries its own crew: the truck stays on roads, the crew walks out on foot to cut line and comes back. The 13-slot contract of D102 stays; the 3 hand-crew slots are always **masked as absent** (no separate hand-crew unit). The fleet sampler stays off. Code still defaults to 2 · 2 · 0 · 2 until 4d switches `units.fleet` to 3 · 4 · 0 · 3 (with the engine crew on foot) and the baselines are re-run | One fleet keeps training, baselines and the demo comparable; a truck with its own crew is how Lebanese Civil Defense works | ✅ team 2026-10-30 |
| 2026-10-30 | **Unit types, 13 slots and the fleet per episode (D102), accepted (team 2026-10-30) (Phase 4c of D100); fleet fixed by D103.** Contract v2 amended (CONTRACT_VERSION stays 2, as D100 planned): `UnitType` HELI · ENGINE · HANDCREW · DRONE (`CREW` = alias of ENGINE), `HandCrewMode` LINE · RETREAT · HOLD, engine modes = the v1 crew modes (LINE becomes hose lay in 4d); 13 fixed slots heli ×3 · engine ×4 · handcrew ×3 · drone ×3, `ACTION_NVEC` 26 dims / 875 logits, vec 13 + 12·13 = 169. Absent slot: sector mask only 0, mode mask only its no-op (heli HOLD · engine RETREAT · handcrew RETREAT · drone RETURN), status block all zeros, its action ignored. Fleet per episode (`src/env/fleet.py`), first match wins: `--fleet h,e,c,d` (= `units.fleet_override`, so workers and config_hash get it) → a set entry's `fleet` (v1 sets: 2 · 2 · 2) → `scenario.fleet_sampler` (off by default; ranges heli 1–3 · engine 1–4 · handcrew 0–3 · drone 0–3 🔴, own seeded streams for the fleet and its turnouts so the rest of the scenario does not move) → `units.fleet` = 2 · 2 · 0 · 2 (the v1 fleet; with it every scenario draw is the v1 draw). Hand crew turnout 10–20 min 🔴. `--fleet` on make_sample_episode, run_set, ppo_smoke, benchmark (acceptance and the realism audit measure the default fleet). Report: `docs/audit/simv2/phase4_progress.md` | D99 fleet, D100 design | ✅ team 2026-10-30 |
| 2026-10-30 | **Real geography in the simulator (D101), accepted (team 2026-10-30) (Phase 4b of D100).** OSM road caches record CRS, origin and coverage; a cache serves a tile only if it covers it in the same CRS (exact translation), else refetched; gzipped; rasterised into `TileMap.road_class`; a 30 m drivable road graph (`src/units/roadgraph.py`, class speeds 40/25/15 km/h 🔴). On real tiles the helibase is the nearest of Beirut / Rayak / Hamat / Kleyate Air Base, dip sites are window water with a 3 × 3 all-water block plus the sea (OSM coastline), Qaraoun and Chabrouh, and crew water points sit on the nearest drivable road cell within 30 m (`real_geography.enabled`; synthetic maps keep the random rules). Bank-tile road caches stay local (like the bank tiles); held-out tiles + `bank_28` committed. Report: `docs/audit/simv2/phase4b.md` | the road caches were in the 256² frame (1.92 km off) and did not cover the 384² ring; random bases/dips are not defensible. Changes every real-tile episode (helibase, dips, water points) | ✅ team 2026-10-30 |
| 2026-10-29 | **Phase 4 design (D100), accepted (team 2026-10-29, as a whole).** `docs/audit/simv2/phase4_design.md`: OSM roads in the sim (with a frame check), real helibases and dip sites, unit types 3 helicopters · 4 engines · 3 hand crews · 3 drones, movement per type, statuses REFUELING / CAUGHT / WAITING, orders persist + intercept, drones as visible scouts until 4b, episode format v2, five unit numbers changed | design before code (PHASE4_GUIDE §4). Team: proposed numbers accepted (🔴 stay flagged → sensitivity list); drones = visible scouts until 4b; bucket stays 700 L (1,100 L = ablation); cut order if late: drones → heli intercept → WAITING → hose lay | ✅ team |
| 2026-10-29 | **Fleet max 3 · 4 · 3 · 3 (D99).** Up to 3 helicopters, 4 engines (trucks: roads only, pump, hose lay), 3 hand crews (on foot, cut firelines), 3 drones; sampled per episode in training, hand-picked via a scenario field / CLI | Lebanese response mixes Civil Defense engines and on-foot crews; the 7 ground slots of PHASE4_GUIDE split 4 + 3 | ✅ team |
| 2026-10-29 | **Demo viewer = the web viewer; Unreal frozen (D98).** `web/` (TypeScript + three.js) is the demo viewer; `unreal/WildfireSim`, `unreal/Wildfire` and `src/ue_bridge/` get no new work. The viewer draws **only Python's recorded paths** (no viewer-side routing; the truck A* in `web/src/lib/tracks.ts` goes once episode format v2 carries paths). Replaces S1 (2026-10-18) | one viewer, already on the website; D59 spirit: behaviour lives in Python only | ✅ team |
| 2026-10-29 | **Team (Charbel):** Phase 4 simulation is Charbel's (Python), the viewer is Antonios's; **freeze Nov 6 (hard)**, replaces Oct 31 – Nov 1; merges into main **only through PRs**; D93–D97 stay proposed (to confirm with Antonios); tag `python-sim-v2.0.0-alpha.2` pushed | verification 2026-10-29: Phase 4 not started, viewer plays only sim-v1 episodes, two merges went to main without a PR | ✅ team |
| 2026-10-27 | **The 3D viewer on the project website (D97), proposed.** The site build also builds `web/` with `vite build --mode site` into `site/build/client/simulator/`, so the website serves the live viewer at `/simulator/` (Express and Cloudflare); the Simulator section gets an "Open the live viewer" block with links into 4 recorded episodes, plus buttons in the hero and header. Site mode: no Google Fonts (CSP `default-src 'self'`), neutral page text, no course name, a link back to the site; `site/scripts/check-viewer.mjs` fails the build otherwise. CI installs `web/` dependencies for the site jobs and runs them on `web/**` changes. Changes D83's "not a simulator": the Python simulator still never runs on the site, the viewer replays recorded baseline episodes in the browser | team request 2026-10-27: visitors should click and watch the simulator live | proposed |
| 2026-10-27 | **Realistic water in the viewer (D96), proposed.** (1) Reservoir surface: 6 wind-aligned deep-water waves (ω = √(gk)) + ripples, sky reflection with Schlick Fresnel (F0 0.02) and the real sun glint (shared sky state `web/src/lib/sky.ts`), Beer–Lambert depth colour from the carved basin (clear shallows fading into the bank, broken foam). (2) Drops and sprays as GPU particles (`WaterFx.tsx`), closed-form linear-drag flight per particle: drop = ~3,000 particles from the Bambi bucket over 1.6 s, a core (vt 26–38 m/s, falls almost freely) + 30 % mist (vt 3–5 m/s, drifts downwind), splash, release point aimed upwind so the water lands on the sim's target; spray = hose laid from the truck to a nozzle ≤ 22 m from the target, jet at 24 m/s at the elevation that lands it, continuous while the sim reports `spray`. (3) **Fix:** a frame's drop event happened during the minute *before* it; the helicopter track now passes over the drop point at that moment and flies its drop run (±0.6 min) under the smoke-column rule, so it is actually at drop height (before: it dived a minute late, 200–700 m away, and stayed ~340 m up) | water was a blue cylinder (drop) / a 0.9 s stick (spray) and a flat disc (reservoir); the drawn helicopter was never over the water it dropped. **Viewer only** | proposed |
| 2026-10-27 | **Water points drawn at the roadside (D95), proposed.** The sim gives each crew water point as a cell point; the viewer draws its tank beside the nearest drivable road within 30 m (marker ring 0.5 m clear of the road edge, side nearer the sim point, not in water, not on another tank; else the sim point, stepped off any footpath), keeps trees/shrubs/houses out of its 6 m footprint, and parks an engine that is refilling there on the road beside it (`web/src/lib/waterPoints.ts`) | tanks were drawn at the bare cell point, overlapping houses, trees and roads placed in the same cell. **Viewer only** (the sim's water points and refill rules are unchanged) | proposed |
| 2026-10-27 | **Land around the window drawn like the window (D94), proposed.** `World.tsx` gets a third level, DETAIL: every 1.92 km chunk whose nearest point is within `worldDetailM` (quality preset: High 2,400 m / 20,000 trees per chunk, Medium 2,000 / 10,000, Low 2,000 / 3,000) of the point looked at is drawn with the window's own pipeline: 10 m mesh, the window's ground-texture recipe at 3.75 m texels, individual trees/shrubs/houses from the same layout code, built a slice per frame (cheap stand-in shown meanwhile). Shared code: `web/src/lib/patch.ts`. Cost (RTX 3050 laptop, High, 2026-10-27): 24 → 33–57 M triangles, 85–99 → 47–84 FPS | outside the 3.84 km window the land was a blurry 40 m vertex-colour mesh with blob forests: only the focused map looked right. **Viewer only** | proposed |
| 2026-10-27 | **Real roads in the web viewer (D93), proposed.** OpenStreetMap `highway=*` ways (4 classes: main road, village street, dirt track, footpath) per real tile, cached in `data/roads/<tile>.json` (tile UTM metres, own WGS84→UTM, no pyproj); `scripts/add_viewer_roads.py` (also called by `make_sample_episode.py`) cuts them to the window, turns them like the map and writes the optional `roads` field of the viewer map file. Viewer: road ribbons (`Roads.tsx`), no trees/houses on roads, houses face their street, and the in-between truck path prefers roads (road speeds 40/25/15 km/h, off-road ×0.4, falls back to the off-road route above 70 km/h). Detail: `docs/knowledge/implementation-decisions.md` | trucks were drawn cutting through forest and between houses; real roads are what engines drive on. **Viewer only:** physics, observation, reward and episode format unchanged (the sim's per-minute positions are untouched). OSM data © OpenStreetMap contributors, ODbL | proposed |
| 2026-10-25 | **undici override in the site (D92).** `site/package.json` `"overrides": {"undici": "7.30.1"}`: wrangler 4.152.0 → miniflare pins undici 7.29.1 (newest wrangler pins 7.28.0). Detail: `docs/knowledge/implementation-decisions.md` | Security audit (site job) and Dependabot security updates for /site failed: undici ≤ 7.30.0 has a high advisory (GHSA-4qv8-2p9j-2685, EventSource DoS) plus two moderate; no wrangler release ships a fixed undici, so only an override closes it. undici is a dev-only dependency (local `wrangler dev`), not in the deployed Worker | proposed |
| 2026-10-25 | **Team (Charbel):** D86–D88 accepted; push `feat/simv2-speed` (Charbel opens the PR); tag `python-sim-v2.0.0-alpha.2` on `146bb02` approved (created locally; pushing it needs a separate OK); rebuild the training bank and the test tiles at 384² now (same centres, realism check, 3 km hold-out re-check, no set regeneration) | the 256² tiles could not hold the 192 window (D89 (a), (b)) | ✅ team |
| 2026-10-25 | **384² tiles with an identical centre (D90), proposed.** `tiles.tile_cells: 384`, `centre_cells: 256`: `build_tile` reads the central 256² on its own 256-cell grid (exactly as v1) and the ring on the 384 grid. A plain 384² build changed the centre (damour_test: 62,262 elevation cells up to 1.46 m, 147 land-cover cells; GDAL interpolates the transform along each target row). Result: 62 / 62 rebuilt tiles (60 bank + 2 test) identical in elevation, land cover, fuel, value, canopy, villages, cedar, water; crew water points differ in 464 cells, every one a village / water body cut by the old edge (`scripts/check_tile_centres.py`, `experiments/20261025-1053_check_tile_centres`). Sources: the 6 whole COGs downloaded once (233 MB, `scripts/fetch_tile_sources.py`, `data/raw/sources/`) instead of per-tile HTTP reads (~50 MB per tile); identical tiles. All 60 v1 test fires now fit W 192 (strict xfail → test). Val tiles untouched (Phase 2 build) | same real place, more room: 53 / 60 sampled training fires now start outside the old 65 × 65 region | 🟡 proposed |
| 2026-10-25 | **Bank tile size keeps the hold-out (D91), proposed.** At 384² five bank tiles come within 3 km of a held-out tile (bank_04/07/14/15 2.41–2.51 km to Horsh Ehden, bank_22 1.25 km to Bentael). `build_tile_bank.py --build`: each bank tile at the largest size (steps of 16, 384 → 256) that keeps 3 km from every held-out tile at its built size → 55 × 384², 4 × 336², bank_22 256²; all 65 training tiles ≥ 3 km (closest 3.13). Picking still uses the v1 size (same 60 centres); `--build` no longer re-picks | keeps the geographic hold-out without dropping regions | 🟡 proposed |
| 2026-10-24 | **Speed step decisions (team, Charbel).** (1) Window **192** / obs 96 × 96, 6 h episodes. Training time is accepted (overnight runs on several machines), so the "PPO ≥ 100 dec/s, else 128" rule is replaced: **§15 budget at 192 = PPO ≥ 75 dec/s, 1 env ≥ 30**. (2) **D78 accepted** (how each target is measured). (3) The physics FAILs are **accepted grid-limit exceptions**: every direction 0.947 (target 0.95) and L/B 1.28 at FM4 5 m/s (target ±25 %); `acceptance.py` shows ACCEPTED EXCEPTION only while they are no worse. (4) **D79–D85 (Antonios) accepted.** D80 (Tailwind 4 in `web/`) was a build fix only: class renames so `npm run build` works again; the viewer's `contract.ts` is still v1 and nothing it shows changed. (5) sim-v2 freeze **Oct 31 – Nov 1**; Phases 3 and 4b only if time | 192 keeps 60 % of do-nothing fires inside the window for 6 h (128: 47 %) and passes the difficulty rows; the speed it costs is paid in wall-clock hours, not in a smaller task | ✅ team 2026-10-24 |
| 2026-10-24 | **Window 192 by default; what it implies (D89).** `scenario.window.cells: 192`, `acceptance.py` speed budgets per window (192: 30 / 75; others 50 / 100). Found when switching: (a) the frozen **test** tiles are 256 × 256, so 54 of 60 test fires cannot be replayed with a 192 window (their window leaves the tile): the v1 test set replays only at W 128 until the sets are regenerated on bigger tiles at the freeze (D73); `test_every_test_scenario_fits_the_default_window` is a strict xfail until then; (b) the 60 **training** bank tiles are 256 × 256 too, so with a centred 192 window every training fire starts in the central 65 × 65 cells of its tile (~6 % of the area). Rebuilding the bank (and test tiles) at 384² was already listed in Phase 2 §5 item 5 as needed if 192 is picked | team picked 192 (row above); (a) and (b) are facts to plan before the freeze | ✅ team (window) · (a), (b) **resolved 2026-10-25 by the 384² rebuild (D90, D91)** |
| 2026-10-24 | **Optional Numba kernels (D86).** `src/accel.py`: the fire's accumulator step (`front_update`) and the crew truck's Dijkstra (stops at the goal) as compiled loops; optional extra `speed` (`numba>=0.62`, installed 0.68.0); without it or with `WILDFIRE_NUMBA=0` the NumPy/SciPy code runs. **Identical results:** 5 long validation fires (6 h each, 1,800 physics minutes, 360 decisions, 341 truck routes) equal after every minute in every fire array, every unit attribute, every action, reward and observation (`scripts/check_accel.py`, `experiments/20261024-1944_check_accel_W192`); `tests/test_accel.py`. Speed (W 192, 3 alternating runs): fire only 1,006–1,031 → 1,646–1,693 steps/s, 1 env 41.0–41.6 → 53.1–53.2 dec/s; PPO 74.6 → 75.7 (within noise: the learner, not the env, limits PPO at obs 96) | team approved Numba for this step (2026-10-22); a benchmark proved it needed (CLAUDE.md: Numba only then) | ✅ team 2026-10-25 |
| 2026-10-24 | **Equal-cost truck routes: fixed tie rule (D87).** The route is read back from the goal: step to the neighbour u with dist[u] + cost == dist[cell] exactly, the lowest cell index if several qualify (was: SciPy's predecessor array, which depends on heap order). Same distances in SciPy and Numba → same route | needed for identical results with and without Numba; on the 341 routes of the 5 check episodes it changed 0 routes vs the old code | ✅ team 2026-10-25 |
| 2026-10-24 | **Threat map on the pooled grid (D88): an observation change.** `scenario.threat.pool: 2`: the threat map (obs channel 9) is computed on 2 × 2 blocks (60 m): a block burns if any cell burns, can receive fire if any cell is UNBURNED/WET, has the mean ROS of its cells with ROS > 0 (per direction, computed once per ROS field) and the smallest wet time left; repeated to 30 m for the helicopter script (most-threatened asset = value × threat). Measured alone (W 192, 60 val fires, nearest-flames): the map the agent sees differs from the old max-pooled 30 m map by 0.09 on average (median per-fire 95th percentile 0.31) over cells the fire can reach; same escape verdict on 60/60 fires, value lost 2,105 → 2,029, return −5.54 → −5.30; threat map 5.7 → 2.9 ms per call (one process); 1 env 45.2–47.3 → 50.5–63.6, PPO 81.6–85.7 → 88.9–94.0 dec/s (3 alternating runs each) (`scripts/compare_threat.py`, `experiments/20261024-2053_compare_threat_W192`). `pool: 1` = Phase 2 behaviour | the agent only sees 60 m anyway; ~10 % more PPO throughput at 192 | ✅ team 2026-10-25 |
| 2026-10-22 | **certifi security floor (D85).** `pyproject.toml` `[tool.uv] constraint-dependencies = ["certifi>=2026.10.19"]`; uv.lock gains only a `[manifest]` constraint, no version changes. Detail: `docs/knowledge/implementation-decisions.md` | Dependabot alert #20 (certifi < 2026.10.19 trusts emSign roots with compromised intermediate keys) stayed open after the bump; the lock change makes GitHub re-scan uv.lock and the floor prevents a downgrade | ✅ team 2026-10-24 |
| 2026-10-22 | **Project site on Cloudflare Workers; team photos (D84).** Production = Cloudflare Workers with static assets (`site/wrangler.jsonc`, Worker `wildfire-rl-site`): Cloudflare serves `build/client`, `site/worker/index.ts` answers only `/api/*` (`run_worker_first`). API rules + security headers moved to `site/shared/api.ts`, used by both Express and the Worker (a test checks they answer the same; `client/public/_headers` repeats the headers, test-checked). New `deploy-site.yml`: every PR into `main` touching `site/` gets a preview version (`wrangler versions upload --preview-alias pr-<n>`, URL commented on the PR), every merge into `main` deploys production; secrets `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` (skips with a notice until set and on fork PRs); `site.yml` adds a no-account dry run (`npm run cf:check`). Dev deps wrangler 4.152.0, @cloudflare/workers-types 5.20261022.1; `compatibility_date` 2026-10-01. Team pictures (supplied 2026-10-22) as round avatars in the Team section (480 × 480 squares centred on the face). Card grids aligned row by row with CSS subgrid. Express stays for local development and Node hosts | team asked for Cloudflare deployment files and team photos; Workers static assets is Cloudflare's current recommendation over Pages, Express cannot run as-is on Workers, and one shared API module keeps the two servers identical | ✅ team 2026-10-24 |
| 2026-10-22 | **Project website in `site/` (D83).** A descriptive one-page site about the project (not a simulator): React 18 + TypeScript + Tailwind 4 page built by Vite 8 (same pins as `web/`), served with a small JSON API by **Node.js + Express 5.3.0** (`/api/health`, `/api/content`). All text and numbers in one typed file `site/shared/content.ts`, copied from PROJECT.md/README (only baselines in the results table; "PPO not trained yet" stated). Look modelled on claude.com (ivory/ink/beige panels, serif headings, clay accent; style only, no Claude branding) with self-hosted open fonts Source Serif 4 + Inter (`@fontsource-variable`, 5.3.1 / 5.3.0). No mention of the course, university or instructor (team request; screenshots' "· COE550" painted over); credits to Antonios Saliba and Charbel Chaaya. Tests with Node's built-in runner via `tsx` (no vitest/supertest); security headers by hand (no `helmet`); local fonts and images only (CSP `default-src 'self'`). CI `site.yml` (type check, tests, build, smoke test, artifact `site-build`); `security.yml` audits `site/package-lock.json`; label `area: site`; skill `/site-dev`. Not deployed; host = team decision | team asked for a professional, responsive website presenting the project A–Z, made with React, Tailwind, Node.js, TypeScript and Express | ✅ team 2026-10-24 |
| 2026-10-22 | **PR format: no title length limit for bots (D82).** `scripts/ci_pr_format.py` skips the 72-character limit when the PR author is `dependabot[bot]` or `github-actions[bot]`; the `type(scope): summary` format is still required | Dependabot PR #21 ("chore(deps): Bump certifi from 2026.7.22 to 2026.10.19 in the uv group across 1 directory", 89 characters) failed `pr-format.yml`; the bot writes its own titles and cannot shorten them | ✅ team 2026-10-24 |
| 2026-10-22 | **Integration CI split for contract v2 (D79).** `integration.yml` has two jobs: `simulator-episode` records an episode with the current simulator and checks the file with the new `scripts/check_episode.py` (keys, contract version, cell indices, cell states, event types, map layers; artifact `episode-current-sim` for Unreal); `viewer` builds the frozen v1 web viewer and plays the **committed** v1 episode `chouf_01_r10c24k1_nearest_s3` in headless Chromium (artifact `viewer-build`) | Since D72 the simulator records v2 and the frozen viewer accepts only v1, so the old single job ("record, then play in the viewer") failed on every run by design | ✅ team 2026-10-24 |
| 2026-10-22 | **Web viewer on Tailwind CSS 4 (D80).** A Dependabot security PR (merged via a Copilot conflict fix, `6f7427f`) moved `tailwindcss` 3.4.14 → 4.3.3 without migrating, so `npm ci && npm run build` broke in CI (laptops still had 3.4.14 in `node_modules`). Finished with the official `@tailwindcss/upgrade` 4.3.3: `@tailwindcss/postcss` 4.3.3, design tokens from `tailwind.config.js` (deleted) to `@theme` in `src/index.css`, renamed utilities (`shadow`→`shadow-sm`, `rounded`→`rounded-sm`, `backdrop-blur`→`backdrop-blur-sm`, `outline-none`→`outline-hidden`, …), v3 border-colour + button-cursor compatibility rules. Two codemod mistakes reverted by hand (a `"blur"` DOM event and a `"ring"` legend marker). Versions pinned exactly | Tailwind 3 pulls in packages with high advisories (braces GHSA-vfj7-8cjw-p6xm, postcss-selector-parser GHSA-rj75-hqrm-r3gf) whose only fix is v4; `npm audit`: 7 → 0. No contract or feature change; screenshot check 2026-10-22: HUD, side panel, timeline render as before | ✅ team 2026-10-24 |
| 2026-10-22 | **Security audit + workflow lint in CI; pillow 13 (D81).** New `security.yml` (pip-audit 2.10.1 on `uv export` of uv.lock + `npm audit --audit-level=high`; on lockfile changes and Mondays) and `workflow-lint.yml` (actionlint 1.7.12 + shellcheck, checksum-verified download). `uv.lock`: pillow 12.3.0 → 13.0.0 (via matplotlib; 24 advisories fixed in 13.0.0), nothing else moved. `weekly.yml`: `ls` → bash glob (shellcheck SC2012). CodeQL / dependency-review not used: they need GitHub Advanced Security on a private repo | CI broke twice from things no check looked at (a dependency bump, a workflow edit); both checks are free and run on any repo | ✅ team 2026-10-24 |
| 2026-10-22 | **Phase 2 close-out, team decisions (evening).** Numba approved for the "Numba + window pick" step only (before Phase 4); sim-v2 freeze moves to **Oct 29**; SIMV2_BRIEF revised: Phase 4 unit behaviour in Python `src/units` (D59), one owner; Phase 5 adds a sturdier escape rule (k = 1 / 3 / 5 BURNING cells in a 2-cell border band for ≥ 10 min), a realistic scenario mix labelled easy / hard / extreme, and the C_escape calibration; Phase 5 targets = the escape-based difficulty rows of the acceptance table (replace "nearest puts out 30–50 %") | 192/96 trains at 75–84 dec/s, Numba estimate 89–99; one burning border cell is a fragile trigger; training fires escape more than validation | ✅ team 2026-10-22 |
| 2026-10-22 | **Acceptance table (D78).** `docs/audit/simv2/ACCEPTANCE.md` + `scripts/acceptance.py`. Physics: every direction ≥ 0.95 · Phase 0 lean ±15° · L/B ±25 % for U ≤ 5 m/s · caps · smoulder ≤ flaming + 120. Difficulty (Phase 5 targets): do-nothing escape 35–55 % · nearest 15–35 % · nearest beats do-nothing ≥ 70 % paired · train mix ≈ val. Speed: PPO training ≥ 100 dec/s at the picked window · 1 env ≥ 50. Pipeline: 0 masked actions · reload identical · 0 failed tests. All PASS at the freeze. **Our interpretations:** lean at 60 min; smoulder on do-nothing; "beats" = higher episode return, ties not counted; train ≈ val = do-nothing escape within 10 points on 60 sampled training fires (seeds 50,000–50,059); reload = PPO checkpoint. Run 1 (W 192, commit `f564896`, 7.6 min): **9 PASS / 5 FAIL** | one place that says whether sim-v2 is ready | ✅ team (targets 2026-10-22, interpretations 2026-10-24) |
| 2026-10-22 | **Correction: "every direction ≥ 0.95" was rounded (D60 row).** The minimum has been **0.947** (FM4, 10 m/s, ray 206.6°) in every run since Phase 1; docs now say 0.947. Below the acceptance target by 0.003 | found by the acceptance script | ✅ fact (no physics change) |
| 2026-10-22 | **Phase S accepted; Phase 2 framing (team).** Speed tuning moves into Phase 2; no Numba yet; D71 stays proposed; the §15 ≥ 300 target is measured with the PPO smoke test from now on. Phase 2 goal: bigger area, same or better training speed | Phase S showed real training at 73.5 dec/s; the pool benchmark does not predict it | ✅ team 2026-10-22 |
| 2026-10-22 | **Contract v2: window, pooling, sectors (D72).** `CONTRACT_VERSION = 2`. Physics window W × W cells of 30 m from config (`scenario.window.cells`, multiple of 16); agent grid = W/2 × W/2 (2 × 2 pooling; burning/wet/threat/positions max, others mean); 8 × 8 sectors of W/8 cells; units act on the full window; `GridVecExtractor` adapts (64 or 96). Frozen mirrors stay at v1: `web/src/contract.ts` (web viewer frozen) and `WfContract.h` (sim-v1 core); `check_contract_sync.py` compares them against the v1 values | bigger area without a bigger network input; one v2 bump for Phases 2 + 4 | ✅ team (contract v2; mirrors stay at v1: ✅ team 2026-10-22 evening) |
| 2026-10-22 | **Escape ends the episode (D74).** A BURNING window-border cell = escaped initial attack → `terminated`, reward term `escape` = −C_escape/V_norm (`reward.yaml escape_penalty: 10000`, 🔴 placeholder ≈ the extra loss measured between a 128 and a 256 window), `info["escaped"]`, `escape` event, escape rate a main eval metric; no fire-out bonus on escape. Part of contract v2. Baselines re-measured (W 128: escape 53 / 52 / 47 % do-nothing / random / nearest) | without it, losses outside the window are free (agent could push fires out); the task is initial attack | ✅ team 2026-10-22 (rule) · C_escape 10,000 stays a placeholder until Phase 5 (✅ team, evening) |
| 2026-10-22 | **v1 sets and recordings on bigger tiles/windows (D73).** The 3 val-set tiles rebuilt at 384² around the same centres (inner 256² = old tile up to resampling: elevation 0.2–0.3 m, 0.25 % land-cover cells); a v1 spec replays in the same place of the map with a W frame (window centre +64, ignitions/station +(W−128)/2); recordings replay from their header (`scenario_from_record`), not by re-sampling. Tile builder stops on a failed DEM download (it built Bentael as a flat 0 m tile) | measure windows up to 256 on the frozen val set without editing it | ✅ team 2026-10-22, until Phase 6 (sets regenerated at the freeze) |
| 2026-10-22 | **Window size by measurement (D75): aim 192/96, pick after the Numba step.** Edge reach (val do-nothing / nearest, 6 h): W 128 53/42 %, 160 42/40 %, 192 40/33 %, 256 35/32 % — no window ≤ 256 meets the brief's ≤ 20 %. Team rule: pick 192/96 if its training speed ≥ 100 dec/s, else 128/64. Measured 192/96 = 74.9 dec/s (Numba fire + crews est. 89–99), 128/64 = 136.3 → 128/64 by the rule today. Team (evening): **aim 192/96** (obs 96 × 96, 2 × 2 max-pool), 6 h episodes; final pick after a Numba speed step (192/96 if PPO training ≥ 100 dec/s, else 128/64); `window.cells` stays 128 until that pick. Acceptance run 1 at 192: PPO 83.5 | speed vs area trade-off measured, `docs/audit/simv2/phase2.md` | ✅ team 2026-10-22 (aim) · final pick: Numba step |
| 2026-10-22 | **Second fires keep a border margin (D76).** `ignition.border_margin_cells: 20` (600 m, 🔴) in the training sampler and `make_scenario_set.py` | with the escape rule a fire started on the border escapes at once (val v1: `val_akkar_01_04`, 1 cell from the border, minute 9) | proposed |
| 2026-10-22 | **Training speed settings (D77).** `ppo_smoke.py` switches: compact observations (uint8 binary + float16 channels through the pipes and in the rollout buffer, `src/agents/compact_obs.py`; env unchanged), 4 learner torch threads, 14 workers, n_steps 512. Float32 at 14 × 512 (or 10 × 1024) at 96² does not fit in memory (3.45 / 4.92 GB) | 128/64: 136 dec/s vs Phase S 73.5 | ✅ team 2026-10-22 (default settings) |
| 2026-10-22 | **PPO smoke-test setup (D71), proposed.** `scripts/ppo_smoke.py`: MaskablePPO, 10 `SubprocVecEnv` workers on the train split, ~100k decisions, seed 0. Network `src/agents/features.py` `GridVecExtractor`: 4 convs (14→32 k5 s2 → 64 → 64 → 64, 128→8×8 = one value per sector) → linear 256, vec → linear 64; heads pi/vf [256]; 1.43 M params. n_steps 256, batch 512, 4 epochs, lr 3e-4, γ 0.99, GAE 0.95, entropy 0.01, clip 0.2 (SB3 defaults except n_steps/batch). `evaluate(..., extra_policies=)` lets a trained model run on the val set next to the baselines | checks the training pipeline end to end (masks, logging, checkpoints, val eval, speed) before the learning brief; NOT a result, the real network/hyperparameters come with the learning brief | proposed |
| 2026-10-21 | **Training scenarios match the validation mix (D69).** `ignition.second_fire_prob: 0.32` (second fire starts 0/10/20 min later), `wind.shift: enabled, prob 0.18, speed_sigma_mps 2.0` (same recipe as `make_scenario_set.py`), `start_hour: day_hours [7, 16], day_prob 0.333` (53 % of starts outside 06–18; val 52 %). Replaces the 2026-10-15 day weighting (0.75 in 08–18). The second-fire and shift draws use their own generator (`default_rng([variation_seed, 5])`), so all other draws are unchanged; `phase0_lean` pins the recorded mix. Frozen sets untouched | Training was 1 fire, no shift, 21 % night while validation is 32 % two-fire, 18 % shift, 52 % night: the val score measured a mix the agent never practised | ✅ team 2026-10-21 |
| 2026-10-21 | **Long-range spotting from crown cells (D70).** `spotting.crown_max_cells: 20`: embers from a crown-fire cell land 2–20 cells (60–600 m) downwind; surface cells keep 2–5 (60–150 m). Same ember probability and number of random draws. 🔴 order of magnitude from crown-fire spotting reports (hundreds of m to > 1 km in extreme Mediterranean pine runs); 20 is ours | 150 m was far below what crown runs throw; long-range spotting is how real fires jump lines and escape | ✅ team 2026-10-21 |
| 2026-10-21 | **L/B > 4 accepted as a stated limitation (D68).** Very elongated wind-driven fires stay too narrow on the 16-direction grid (FM1 10 m/s 1.71×, FM4 5 m/s 1.28×, FM4 10 m/s 2.63× vs Anderson 1983; within ±25 % up to L/B ≈ 3). No more directions / lattice correction. §8.1 L3; the 3 strict-xfail tests stay with the reason "accepted limitation". Closes the Phase 1 open question (2) | 1–2 days of risky work and a slower simulator vs a limit we can measure and state; training time matters more | ✅ team 2026-10-21 |
| 2026-10-21 | **Target-fuel smoulder rule, X = 120 min (D67).** `fire.spread.max_front_wait_min: 120`: a burning cell keeps burning for a front into a neighbour only if that front arrives at most 120 min after the cell's own flaming time; slower fronts are abandoned, so a cell burns at most flaming time + 120 min (the 360-min per-fuel cap stays as a backstop; smouldering next to WET cells, D1, is separate). Measured on the 60 validation fires (`scripts/diag_smoulder.py`, do-nothing): cells still BURNING at the end 577 → 214 (−63 %), burned ha mean 233 → 223 (−4 %), fires out 0 → 1, edge reach unchanged 48 %; village run val_bentael_01_18 still burns 1,166 of 1,219 village cells (X = 60: only 732, rejected as too strong; X = 240: 333 cells still burning, too weak). Closes the Phase 1 open question (1). **Side effect, accepted by the team 2026-10-22 (§8.1 L5):** a front slower than the source's flaming time + 120 min is abandoned, so backing fire in dry timber against ≥ 2 m/s wind and calm village-to-village creep stop instead of creeping on (`test_default_x_abandons_timber_backing_against_wind_but_not_grass`) | Villages and grass were ringed by "flames" for up to 6 h (sync report 2026-10-21: 1,265 cells incl. 189 grass) | ✅ team 2026-10-21 |
| 2026-10-18 | **CI cleanup + integration (D66), proposed.** Fixed: `npm ci` failed on every viewer job since the Dependabot bump to Vite 8 (`@vitejs/plugin-react` 4.7 only allows Vite ≤ 7) → plugin 6.1.2 (Vite 8 peer); the labeler failed on Dependabot PRs (read-only token) → `pull_request_target` (never runs PR code). New: `integration.yml` (current simulator records an episode → viewer build → headless Chromium with software WebGL plays it, `web/tests/ci/integration.spec.ts`; artifact `viewer-current-sim`), `pr-format.yml` (`scripts/ci_pr_format.py`: title `type(scope): summary`, description What / Why / How it was tested from `.github/pull_request_template.md`). Removed: `web.yml` (inside `integration.yml`), `release.yml` (no `v*` release was ever made; versions per simulator, D65), `stale.yml`. Still open: 2 dev-only npm advisories (braces, postcss-selector-parser) through Tailwind 3; the fix is the Tailwind 4 migration | Viewer CI was red; the simulator and the viewer were never tested together; PR titles were GitHub defaults ("Work", "Feat/simv2 phase1") that end up in `git log` | 🟡 proposed |
| 2026-10-18 | **Versions per simulator (D65), proposed.** Four version lines with annotated tags on `main` and one notes file each in `docs/releases/`: Python simulator `python-sim-v0.1.0` (`ca63e54`) · `v0.2.0` (`ffd0eb2`) · `v1.0.0` (`d1b2f72` = `sim-v1`) · `v1.1.0` (`1852edc`) · **`v2.0.0-alpha.1` (`f58c362`, current, GitHub "Latest")**; web viewer `web-viewer-v0.1.0` (`642ec90`) · `v0.2.0` (`aaa4fae`) · `v0.3.0` (`8330119`) · `v1.0.0` (`1852edc`) · `v1.0.1` (`7aa804f`); Unreal port `unreal-wildfiresim-v1.0.0` (`6ce64e6`) · `v1.1.0` (`8bf865e`) · `v1.1.1` (`e8eb03c`); standalone Unreal `unreal-wildfire-v1.0.0` (`5a8f910`). Python major = `sim_version`; physics changed before a freeze = `-alpha.K`; `/sim-release` makes `vN.0.0` next to `sim-vN`. Tag names never start with `v`, so `release.yml` (whole-project `v*` releases) is not triggered. `release-notes.yml` publishes each notes file as a GitHub Release. `sim-v1` and `test-set-v1` stay as they are | The project had only marker tags and no release notes per simulator; the README described a 2026-10-16 state. Tags + notes make every version reproducible and explainable | 🟡 proposed |
| 2026-10-18 | **SIM-V2 Phase 1 numbers (D60–D64).** **S2:** 16 spread directions (`spread.neighbours: 16`); a knight move needs fuel (UNBURNED/BURNING) in the 2 cells it passes between; fire box margin 2; threat map uses the same 16 edges; a source keeps burning until its knight fronts arrive (burning band ~60 % thicker than with 8; restricting it turned the no-wind 16-gon back into an octagon). Result: every compass ray ≥ 0.95 of its ellipse rate (was 0.59); L/B vs Anderson within ±25 % up to L/B ≈ 3, still 1.28–2.63× too narrow above ~4 (3 strict-xfail tests). **S10:** `max_edge_burn_min` per fuel (mechanism) but every fuel stays 360 — shorter caps stop ordinary slow fronts (grass 180 blocked grass→forest entry when backing/downhill in 4–130 of 144 edge cells). **S9:** OU wind walk every 15 min, τ 60 min, σ 15° / 15 %, own seeded generator; forecast = expected wind. **Speed:** NumPy rewrites (active pairs, flat indices, slice threat weights) — with `neighbours: 8` + old caps the code reproduces sim-v1 bit for bit. Measured 2026-10-18 i7-13650HX: fire 1,077–1,084 steps/s ✅ · env 53.9–61.1 dec/s ✅ · **10 workers 213 dec/s ❌ (< 300)**. `sim_version` stays 1 until the Phase 6 freeze; results from this branch are told apart by `config_hash` | Brief Phase 1 acceptance; every number measured with `scripts/diag_fire_direction.py` before/after | ✅ team 2026-10-21 (merged in PR #11; S10 numbers superseded by D67, L/B > 4 accepted as D68) |
| 2026-10-18 | **Open questions from Phase 1 (team):** (1) villages still ringed by smouldering cells for up to 6 h — proposed: a smoulder cap keyed on the TARGET cell's fuel (e.g. max wait to light a village) instead of the source's; (2) L/B > 4 still too narrow — accept as a stated limitation, or more directions / a lattice correction of off-axis ROS; (3) training throughput 213 < 300 dec/s — options: wind-walk update 30 min (ROS rebuild 7 ms each), float32 ROS field, threat map every other decision, or Numba for the spread step (allowed by CLAUDE.md now that a benchmark misses) | Need a decision before Phase 2 (edge reach rose 43 % → 48 % with wider fires) | ✅ closed 2026-10-21/22: (1) target-fuel smoulder rule X = 120 (D67); (2) accepted limitation (D68); (3) float32 ROS field (+9 % single env), 10-worker benchmark 282 ± 35 < 300 but 324 counted per busy worker — real training throughput measured in Phase S before any Numba (team OK needed). Team 2026-10-22: `benchmark.py` reports both numbers (slowest-worker and busy-worker), the PPO smoke test's real training speed decides, no Numba. **Phase S (2026-10-22): 73.5 dec/s incl. learning** (2 M ≈ 7.6 h); options in `docs/audit/simv2/phaseS.md` §5 |
| 2026-10-18 | **Python is the only simulator (D59).** Python does ALL physics, training, testing and evaluation. Unreal (and its C++) is for demo and visualization only: it replays Python episode files (format v2) and, for the live demo, draws frames that Python (env + model) streams over the existing TCP bridge. `WildfireCore` is **frozen at sim-v1**: no more C++ ports; `tests/test_ue_core.py` skipped and the parity step removed from CI; the `/parity-port` skill is legacy. Revises SIMV2_BRIEF ground rule 1, S1 and Phase 7 | Porting every sim-v2 change (16 neighbours, roads, sensors, contract v2) to C++ with exact parity would roughly double the physics work before the Nov 22 deadline, for a viewer; one implementation means one thing to test and defend | ✅ team (both students) |
| 2026-10-17 | **GitHub Actions CI (D58):** every PR and push to main runs ruff, the contract-sync check, the C++ core self-tests and the whole pytest suite; viewer typecheck + build; a PR check that **fails** when the frozen test/val sets differ from tag `test-set-v1`, the contract changes without a PROJECT.md row, or an experiment folder lacks config/seed/commit (warnings for PR size, branch name, config/doc reminders); weekly benchmark + val baselines (GitHub runner, trend only); `v*` tags make a Release with the viewer zip. Template workflows removed/fixed. Details `docs/how-ci-works.md` | The team rules were only enforced by local Claude hooks; CI enforces them for both teammates on every PR | 🟡 proposed |
| 2026-10-17 | **Unreal standalone view pass (D53–D57)**, view only: hills beyond the tile widened to 12 km with units on the same drawn surface (helibases/dip sites are 5–25 km out), natural ground colours + distance-faded detail there; auto-exposure range set on the camera (EV100 −3…16, night bias −2 EV) because the night view was black; no motion blur, locked follow camera; bush shadows off; `Tools/build_assets.py` re-runnable. Physics, observation, reward unchanged; 16/16 automation tests pass | Helicopters flew over a void, the night was unreadable, the follow view smeared | 🟡 proposed |
| 2026-10-17 | **New standalone Unreal simulator (D30–D47)**, built fresh from this spec in `Documents/Unreal Projects/Wildfire` (own git repo; source copied to `unreal/Wildfire/` by `scripts/sync_unreal_project.py`, tiles regenerated from `data/maps`, not committed): C++ module `WildfireSim` (Rothermel coefficient table evaluated per cell, arrival-time spread, units, env with contract-v1 obs/action/reward, baselines 1–5, localhost TCP bridge, recorder, 16 automation tests) + view module `Wildfire` (UE terrain/vegetation/fire/sky/units/HUD). Tiles exported from `data/maps` with splits from `configs/tiles.yaml`; test tiles refused unless allowed. Every choice where this spec was silent is listed in that project's `docs/DECISIONS.md` (e.g. episode clock starts at the alarm D34, drop aim D36, threat horizon 360 min D40, vector normalisations D41). Measured: Anderson (1982) error ≤ 9.6 %, crown head 27.7 m/min, heli cycle 4.00 min | User asked for a professional simulator in the new UE project, focused on this spec's objectives | 🟡 proposed |
| 2026-10-17 | **Unreal terrain drawn finer than the cells (D29):** 7.5 m vertices (4 × 4 per 30 m cell), smooth bicubic heights, colours blended from the 3 × 3 nearest cells by round distance with noise-bent boundaries and a fine mottle → no visible 30 m pixels; only changed sectors re-uploaded. Numbers in `objects.json` `terrain`. View only: cells, physics, observation and contract unchanged | User: the terrain resolution looked too poor (blocky 30 m squares) | 🟡 proposed |
| 2026-10-17 | **Unreal objects built from a data catalog (D28):** the look of every real-world object (4 Lebanese tree species, maquis, 2 village house types, snags/ruins, AB 212 + Bambi bucket, 4×4 engine, quadcopter, flames/smoke/wind lean) moved from hard-coded C++ into `unreal/WildfireSim/Content/Visuals/objects.json` (true-size shape assemblies), drawn by one visual class per kind of thing in `Private/View` (VisibleSim's BuildingBlock/GlBlock split). Checked by `tests/test_ue_visuals.py`. View only: no physics, observation or contract change | User asked for real-world-like objects built in a sustainable, scalable way, modelled on VisibleSim | 🟡 proposed |
| 2026-10-17 | **First Unreal build + realistic view (D26, D27):** UE side compiles first try (UE 5.8, VS 17.14, 0 errors/warnings); Demo was washed to white → manual exposure −2 EV (`-WildfireExposure=`) + linear terrain vertex colours; then a code-only realistic view (trees/houses that char, flame tongues, smoke, fire light, sun from the simulated hour, unit models; ~65 fps). View only: no physics, observation or contract change | Scene unreadable (forest pale mint, fire pale yellow, burned grey) and not realistic; user chose code-only (no assets in git) | 🟡 proposed |
| 2026-10-16 | **Unreal Engine 5.8 simulator** (branch `feat/unreal-sim`, merged into main 2026-10-16; D21–D25): sim-v1 physics, units and env ported line by line to a pure-C++ core inside a UE plugin (`unreal/`), standalone build for tests (`scripts/build_ue_core.py`), Python bridge `src/ue_bridge` (`UnrealWildfireEnv`, headless or TCP). Scenario sampling and frozen sets stay in Python. **Parity measured:** 0 differing cells over 15 whole episodes with the random draws off; C++ core 130–384 decisions/s (i5-13420H). UE-side code not yet compiled (no UE on the authoring laptop) — first build checklist in `unreal/README.md`. Open question Q1 (`order_changed` never reset) | User request: implement the agreed physics in Unreal Engine on a separate branch | 🟡 proposed |
| 2026-10-16 | **Code licence: MIT** (`LICENSE`, © 2026 Antonios Saliba and Charbel Chaaya). Third-party map data keeps its own licence (Copernicus DEM, ESA WorldCover CC BY 4.0), stated in the README. Docs refreshed from main: new `docs/how-eval-works.md`, `how-maps-work.md` and `how-env-works.md` rewritten, viewer screenshots in `docs/figures/screens/` (made by `web/scripts/docs-shots.mjs`) | The repo had no licence; MIT is the usual permissive default for student code and is compatible with the data licences | 🟡 proposed — Charbel to confirm licence and copyright line |
| 2026-10-16 | **Realism audit Part A** (`docs/audit/2026-10-16-realism.md`, REALISM_BRIEF): no wind/slope sign or convention bug (synthetic W wind → 89.9°, NE slope → 44.7°, in data and on screen; 95 % of 60 val fires within ±60°) → **sim-v1 stays valid**. Findings for Part B: strong-wind fires ≈ 3× too narrow (grid, L3) → **B7** 16-neighbour spread / FBP L/B; villages ringed by hours of smouldering → **B8** per-fuel smoulder cap (D17); 58/60 val dip sites assumed → **B9**; **B5 edge metric triggered: 43 % of do-nothing fires reach the window edge** (> 20 %); decisions change the outcome in ~65 % of val scenarios | Charbel's concerns (direction, unburned areas, speed, scale, too few crews, impossible task) | 🟡 proposed — **Part B waits for Charbel's OK** |
| 2026-10-16 | **Separate REFUELING unit status** (helicopter refuelling currently reports `refilling`; caught crews report `grounded`) — a `UnitStatus` change, so it rides with B1's contract v2 | Audit A4.2: "Refilling at the helibase with a full bucket" is a real bug in env `info`, episode file, HUD and labels; the observation can't tell water from fuel | 🟡 proposed (contract change, `/contract-change`) |
| 2026-10-16 | **Viewer true size (D18) + continuous fire (D19) + FrameSource (V9) + label declutter + scale bar + assumed dip-site label/water shader**; tree budgets 110k / 50k / 16k; draw-call target dropped (REALISM_BRIEF Part C). No new package | Brief Part C; measured ≈ 100 FPS, p95 ≤ 16 ms on High (RTX 3050 laptop, 1339×950 @ 1.5) | 🟡 proposed |
| 2026-10-16 | **`PW_CHANNEL=chrome`** for browser tests/report + `?view=top` deep link + `web/tests/direction.spec.ts` (D20) | Direction check end to end; Chromium download mismatch on a slow network | 🟡 proposed |
| 2026-10-14 | **Tile bank + geographic hold-out:** 60 training tiles from all of Lebanon (`configs/tile_bank.yaml`, 4 km stride, ≥ 35 % burnable, ≥ 1 village/farm cell, ≤ 30 % water); **test** = Damour–Mechref + Horsh Ehden, **validation** = Bentael; bank tiles ≥ 3 km from them · **Test set (Q4)** `configs/test_set.yaml`: 60 explicit scenarios (20 two-fire, 10 wind shifts, 30 near assets) · **Validation set** `configs/val_set.yaml` · tag `test-set-v1` · FIRMS weighting skipped (no `FIRMS_MAP_KEY`) | Stops overfitting one region; frozen early so nobody tunes on the test set | ✅ team 2026-10-14 |
| 2026-10-14 | `build_tile` **mosaics every DEM / WorldCover source tile** of a window (was: one tile, the rest filled with 0 = "sea") and points rasterio at its **bundled PROJ/GDAL data** | Bug: Horsh Ehden crosses lon 36° → 38 % fake sea; a PostgreSQL install's PROJ_LIB broke rasterio on this laptop | ✅ team 2026-10-15 (REVIEW_ROUND2: rest of report accepted) |
| 2026-10-14 | Horsh Ehden centre moved to 34.315 N 35.975 E (centre-window forest 35 → 58 %) + an approximate cedar box (≥ 1,400 m, 2,619 cells, value 50) · tile split comes from the configs, not from meta.json · approximate hand-drawn Lebanon polygon (±2 km) for the bank · ≥ 6 km between bank centres | Brief: "verify forest share, adjust the centre"; §18 lists Ehden as a cedar asset; stale meta files must not leak held-out tiles | ✅ team 2026-10-15 (REVIEW_ROUND2 D4; cedar box approximate, stays frozen) |
| 2026-10-14 | Scenario-set details: second fire starts at 0 / 10 / 20 min; entries also store per-unit `turnout_min`; validation = 40 Bentael + 10 Chouf + 10 Akkar; an episode cannot end as "fire out" while a scheduled ignition is pending | Brief silent; needed for exact replay and fair fire-out bonus | ✅ team 2026-10-15 (REVIEW_ROUND2 D4) |
| 2026-10-14 | **Reward (Q2)** implemented as the single-divisor §5.6 form; `reward.yaml` 1000 / 5000 / 1 / 500 · **D10 (Q7):** still-burning cells not in the training reward, reported as `burning_at_cutoff_ha`, `value_at_risk_at_cutoff` | Audit: old code divided only the value term | ✅ team 2026-10-14 |
| 2026-10-14 | **D4 effective water (Q6):** extinguish at grass 350 / other 700 effective L; heli efficiency 0.5, hose 1.0 · crew = engine + 15–20 people · **drones `enabled: false`** (masked, channel 12 empty) · **bases, no patrol:** helibase 8–25 km, Civil Defense station, alarm 10–20 min + turnout | Realism; nearest-flames value lost +19 %, burned +51 %, fires out 12→6/20 with D4 (20 seeds) | ✅ team 2026-10-14 |
| 2026-10-14 | Fuel layer is **re-derived from land cover at load** (`scenario.refresh_fuel`) | Tiles store fuel *indices*; adding FM8 / remapping villages would silently shift them | ✅ team 2026-10-15 (REVIEW_ROUND2 D4) |
| 2026-10-14 | Helicopter turnout 5–10 min (same as crews) · staging point kept as crew RETREAT target / drone home · crews spend water on every spray (old code only charged the spray that finished a cell) · an off-window station is reached by straight-line driving until the truck enters the window | Brief silent on these | ✅ team 2026-10-15 (REVIEW_ROUND2 D4) |
| 2026-10-15 | **Crew escape fixes (D15, D16):** auto-retreat picks the safest of 16 directions whose path does not cross fire (was: straight away from the nearest burning cell), and may leave the 128×128 window | Testing found crews retreating onto burning cells and one cornered at the window edge: 4 of 40 crew-episodes caught with nearest-flames (20 seeds) → 0 after | 🟡 proposed |
| 2026-10-15 | **Training start hours weighted toward the day:** 75 % uniform in 08:00–18:00, 25 % in the other hours (`scenario.yaml start_hour`, 🔴). Test/val sets unchanged (frozen, own hours) | Uniform 0–24 h put ~half of training episodes at night with helicopters grounded (5/20 nearest-flames episodes had 0 flight min) | ✅ team 2026-10-15 |
| 2026-10-15 | **Courant 1.0, max 4 sub-steps** (was 0.5 / 8) | Measured as the review asked (claim 3): planar head/back FM1/FM4/FM10 × 0–12 m/s, octagon area and slow fronts give **identical** errors at 0.5 and 1.0 (worst 0.70 %), because the lead carry-over keeps the accumulator exact while a front moves ≤ 1 cell per sub-step. 12 real-terrain episodes: area within 2.3 % (mean 0.34 %); with spotting off, identical. Remaining differences = burn-out timing resolution (≤ ½ min) amplified by the spotting random stream | 🟡 proposed |
| 2026-10-15 | **Embers only from flaming cells** (burn age < flaming time) · a WET neighbour keeps a cell smouldering only if the fire could spread into it (ROS > 0) | Physics review of D1: smouldering cells next to water (up to 6 h) and edge cells kept alive by slow fronts threw embers at the full rate. Effect (do-nothing, 20 seeds): spot fires 18.8 → 10.5 per episode, burned area −0.5 % | 🟡 proposed |
| 2026-10-15 | **Simulator frozen: `sim-v1`** (git tag; `configs/sim.yaml` sim_version 1, config_hash `018aa74ef341`). Benchmarks: fire 1,120 steps/s · env 95.9 dec/s · 10 workers 415.5 dec/s (i7-13650HX). Any later physics/config change = sim_version + 1, baselines re-run, a row here. If the team rejects a 🟡 row above (Courant 1.0, embers, crew escape), that change becomes sim-v2 | FIX_BRIEF Phase 6 | ✅ team rule (FIX_BRIEF) |
| 2026-10-15 | **Viewer dev dependency `@playwright/test` 1.61.1** (pinned; same version as the Playwright MCP's Chromium build 1228) for `web/tests/` browser tests (`npm run test:e2e`) | VIEWER_BRIEF V1/V8 + FIX_BRIEF Phase 8 ask for Playwright tests; launch flags put Chromium on the RTX (`--force_high_performance_gpu`) and stop occluded-window throttling — measurements were on the Intel iGPU without them | 🟡 proposed |
| 2026-10-15 | **Viewer camera areas:** free navigation stays in the window + 2 km or within 1.5 km of the helibase / a reservoir (whichever it is in); just past the edge it stops, far outside (after a follow / fly-to) it eases back; fly-to buttons and following may go anywhere · WebGL context loss shows a message + Reload · North-up sign bug fixed | VIEWER_BRIEF V1 asked to clamp to window + 2 km; a plain clamp would break the helibase/reservoir buttons (sites are 5–25 km away). The reported "crash" was the North-up bug (camera turned away from north and shook around south) | 🟡 proposed |
| 2026-10-14 | **Fix A (Q1):** spread = deterministic arrival-time accumulator (max over neighbours) + seeded per-cell lognormal ROS noise σ 0.15 | Old summed stochastic rule ran fronts 4× too fast (no wind), backing 4–5× (audit §5.4). Now head/back within ±1 % of Rothermel, no-wind area 0.90 πR² (octagon) | ✅ team 2026-10-14 |
| 2026-10-14 | **Caps + sub-steps (Q5):** tan θ ≤ 1.0, ROS ≤ 120 m/min (head capped before the ellipse), adaptive sub-steps (Courant ≤ 0.5, ≤ 8/min) | Peak ROS was 316 m/min; the fixed 6 sub-steps silently capped fast heads | ✅ team 2026-10-14 |
| 2026-10-14 | **Crown-fire proxy pulled into sim-v1** (Rothermel 1991, thresholds in `fire.yaml`) · **villages FM8** (low spread) · **D2 accepted** (a cell burns at least until its front can cross) | Frozen simulator must include crown runs; village value must be losable but not a fuel bed | ✅ team 2026-10-14 |
| 2026-10-14 | Accumulator keeps **one progress value per incoming direction** (8 per cell) | A single shared value let a slow diagonal push bank progress that a straight push finished → point fires 29 % too big; per-direction = exact minimum-travel-time | ✅ team 2026-10-15 (REVIEW_ROUND2 D4) |
| 2026-10-14 | **Burn-out rule (D2 amended):** a cell burns out after its flaming time once no UNBURNED neighbour is still being reached; cap 360 min after flaming. Fronts slower than ~0.083 m/min (30 m per 6 h) stop | Fixed residence (old D2) either stalled slow fronts or kept every cell burning ~6 h (fires could never go out) | ✅ team 2026-10-15 (REVIEW_ROUND2 D4, as amended by D1: WET neighbours keep a cell smouldering) |
| 2026-10-14 → 15 | ~~WET neighbours don't keep a cell burning~~ (made a wet line a permanent barrier). **Replaced (D1, 2026-10-15): a BURNING cell does not burn out while any neighbour is WET (it smoulders); the WET cell's progress stays 0 until it dries, then builds from 0 → water buys ≈ wet left + d/ROS.** Hard cap (flaming + 360 min) still applies; FIREBREAK stays the permanent barrier (spotting can jump it). Wet duration 30 min 🔴, sensitivity 15 / 45 | Real crews use water to cool and slow a fire; the line that holds is cut (LINE). A permanent water line would teach the agent unrealistic tactics and make crews pointless | ✅ team 2026-10-15 (REVIEW_ROUND2 D1) |
| 2026-10-14 | **Crown rule uses the 20-ft wind** (U20 = U10/1.15) and keeps the literal 3.34 × FM10 at 0.4·U20. Crown head ≈ 8× our sheltered FM10 surface run (WAF 0.2), 3.34× FM10 at the same open wind | The brief's test text ("3–4× the surface run") conflicts with its rule; literature rule kept, absolute values 21–46 m/min at 7–12 m/s are plausible. Alternative: `ros_factor` ≈ 1.5 | ✅ team 2026-10-15 (REVIEW_ROUND2 D2: ≈ 8× the sheltered surface run is correct; the brief's "3–4×" was relative to FM10 at the same wind) |
| 2026-10-14 | Per-cell noise draws from the episode Generator at reset → **old seeds no longer replay old episodes** (sim-v1 starts a new seed history) | Determinism holds within a sim version | ✅ team 2026-10-15 (REVIEW_ROUND2 D4; sample runs regenerated in Phase 6) |
| 2026-10-14 | Doc audit: fixed contradictions inside PROJECT.md (village burnability, crew water listed as Won't, threat map/night/fuel listed as Should while in the v1 contract, mode counts, status-vector size, perf numbers) | Claude Code flagged drift between docs and code | ✅ team |
| 2026-10-14 | **Reward scale:** all terms in value units, one `V_norm`; proposed `V_norm`=1,000, `C_crew`=5,000, `c_fly`=1/min, `B_out`=500 (§5.6) | `V_norm`=10 made bonus/penalty invisible and equated a village cell with a trapped crew | ✅ team |
| 2026-10-14 | **Crown-fire proxy** for conifer cells under very dry + strong wind, Rothermel (1991) 3.34 × FM10 (§5.3) | Surface-only forest fires too slow vs real pine fires (L1) | ✅ team (Should, W3) |
| 2026-10-14 | **D1:** in-house Rothermel (NumPy) instead of `pyretechnics`; validated against Anderson (1982), ≤ 8 % error | Fewer dependencies, same physics, test exists | ✅ team |
| 2026-10-14 | **D6:** villages are burnable (low-spread urban-interface fuel) | Otherwise village value can never be lost and priorities can't be learned | ✅ team |
| 2026-10-14 | Performance budget: ≥ 50 decisions/s per env, ≥ 300 aggregate (§15); supersedes the 80 in `src/env/CLAUDE.md` | Training-time math, not an arbitrary number | ✅ team |
| 2026-10-14 | Implementation decisions **D2–D5, D7–D14** (`docs/knowledge/implementation-decisions.md`) still `proposed`: each must be accepted or rejected here, one row each | Rule §11.7: no silent decisions | 🟡 **review this week** |
| 2026-10-14 | Test set freeze moved earlier: freeze as soon as tiles are chosen (target **Fri Oct 16**, latest Oct 25), recorded in a committed file (tile ids + seeds) that hooks block from editing | Code already exists; every day unfrozen risks tuning on the test tile | 🟡 team |
| 2026-10-13 | **v1 spec frozen** as contract v1 | Start building | ✅ team |
| 2026-10-13 | Priorities learned from v1: value map + threat map + value-weighted reward + per-unit sector/mode; 2 fires from W4, 3 in W5 | Team wants priority learning from the start | ✅ team |
| 2026-10-13 | Crews = engine crews with a water tank: new `ATTACK` (spray) + `REFILL` modes; refill travel + fill time count | Refill timing for crews enters the decision, like helicopters | ✅ team |
| 2026-10-13 | Map variation per episode (crop, rotate/flip, fuel/canopy noise, terrain warp) | Avoid memorizing one map | ✅ team |
| 2026-10-13 | Cedar reserves added: Shouf Biosphere Reserve (in the Chouf tile) + Tannourine / Horsh Ehden / Bsharri as candidates; cedar value weight 50 | Team request; high-value asset to protect | ✅ team |
| 2026-10-13 | Fleet & logistics phased: fixed fleet in v1; variable fleet (max slots + masking), unit-unavailable events, 1–3 simultaneous fires in Phase 2; helicopter fuel added; crew fatigue/reinforcements = Could; crew truck fuel + shifts = Won't (crew **water** was promoted to Must the same day) | Keep v1 learnable; add realism once the pipeline works | ✅ team |
| 2026-10-13 | Frontend: React + TypeScript + Tailwind + React Three Fiber | Team's web skills; smooth 2.5D | ✅ team |
| 2026-10-13 | Assume no LAU GPU; public data only; fuel map = stated limitation | Not yet requested / no contact | ✅ team |
| 2026-10-13 | Map tiles chosen from NASA FIRMS fire history + known events; Chouf 2019 area held out for testing | Data-driven, lets us compare with a real fire | ✅ team |
| 2026-10-11 | Deadline: build by Nov 22, buffer Nov 23–29 → 6-week plan + MoSCoW scope | Time | ✅ team |
| 2026-10-11 | Web 2.5D viewer (Three.js) instead of Unity; Unity → Won't | Faster, our skills, no C# rewrite | ✅ team |
| 2026-10-11 | Units = scripted reactive behaviors; only the commander learns | Debuggable; hierarchical RL | ✅ team |
| 2026-10-11 | Commands at **sector** level (64 sectors × 3–4 modes per unit type) | Learnable action space | ✅ team |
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
1. Read `CLAUDE.md`, then only the section of this file you need (it is long). If code and this file disagree, **stop and ask**; don't pick one silently.
2. Never change §5 or §10 (the contract) without telling us to log it in §16 and bump `CONTRACT_VERSION`.
3. Never report an RL result without baselines next to it. Never touch the frozen test set.
4. Simple, readable NumPy over clever code. We must explain every line.
5. Teach step by step; explain *why*.
6. Flag every assumption. Be honest when RL isn't winning.
7. Any decision you make while coding gets a `proposed` row in §16 in the same PR.

---

## 18. ❓ Open questions

- [x] Dr's approval: direction accepted
- [ ] Official deliverables + dates: expected next week
- [ ] Module 3 exam date: expected next week
- [ ] Tiles: confirm with NASA FIRMS history in W1. Candidates: **Chouf** incl. the **Shouf Biosphere Reserve cedars** · **Damour / Mechref** (Oct 2019, held out for testing) · **Akkar** (Qobayat, Qammouaa, Mechmech) · **Bentael** (Byblos) · cedar reserves **Tannourine, Horsh Ehden, Bsharri (Cedars of God)**. Note: high-altitude cedar stands burn less often than coastal pine, so they serve best as a high-value asset next to fire-prone pine/oak slopes
- [x] LAU GPU: assume none
- [x] FireLab / CNRS-L: not contacted → public data only (limitation)
- [x] UI framework: React + TypeScript + Tailwind + React Three Fiber
- [x] **Reward numbers** (§5.6): decided 2026-10-14
- [x] **Crown-fire proxy** (§5.3): accepted, Should, W3
- [ ] **D2–D5, D7–D14**: accept/reject each in §16
- [ ] **Test set**: choose test tile + seeds and freeze (target Oct 16)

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
| **Sector** | W/8 × W/8 cells (16 at W 128, 24 at W 192); one of the 8 × 8 command squares |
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
9. Rothermel, *A Mathematical Model for Predicting Fire Spread in Wildland Fuels*, USDA Forest Service INT-115, 1972
10. Anderson, *Aids to Determining Fuel Models for Estimating Fire Behavior*, USDA Forest Service INT-122, 1982
11. Rothermel, *Predicting Behavior and Size of Crown Fires in the Northern Rocky Mountains*, USDA Forest Service INT-438, 1991
12. Tools: [pyretechnics](https://github.com/pyregence/pyretechnics) · [ForeFire](https://github.com/forefireAPI/forefire) · [ELMFIRE](https://elmfire.io) · [Stable-Baselines3](https://stable-baselines3.readthedocs.io) · [sb3-contrib](https://sb3-contrib.readthedocs.io) · [Three.js](https://threejs.org) · [FastAPI](https://fastapi.tiangolo.com)
13. Data: Copernicus DEM GLO-30 · ESA WorldCover · Sentinel-2 · ERA5 · NASA FIRMS · Hansen Global Forest Change · NWCG fireline production tables

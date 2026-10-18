---
name: parity-port
description: Port a Python simulator change (src/fire, src/units, src/env, configs) into the Unreal C++ core WildfireCore and prove the two still give the same fire, cell by cell. Use after ANY change to physics, unit scripts, observation, masks, reward, scenario export or config keys, before calling the work done, and whenever tests/test_ue_core.py fails.
---

# Python → C++ parity port (SIMV2_BRIEF rule 1)

**Python is the reference.** The C++ core in
`unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core` must match it exactly, and the parity tests
(`tests/test_ue_core.py`) prove it. A change is **not done** until both languages agree and CI is green. The standalone
`unreal/Wildfire` simulator is **not** a port target: its physics is retired (decision S1).

## Where each piece lives
| Python | C++ (`Private/Core`) |
|---|---|
| `src/fire/rothermel.py` | `WfFirePhysics.cpp` `Rothermel()` |
| `src/fire/ros_field.py` (`RosTable`, `directional_ros`, caps, crown) | `WfFirePhysics.cpp` `RosTable`, `DirectionalRos()` |
| `src/fire/moisture.py` · `terrain.py` | `MoistureClassAt()` · `SlopeAndUpslope()` |
| `src/fire/spread.py` (accumulator, sub-steps, burn-out, water, firebreak, spotting) | `WfFireGrid.cpp` (`SpreadSubstep`, `NumSubsteps`, `Spotting`, same names for water/firebreak) |
| `src/units/pathing.py` · `src/env/threat.py` | `WfRouting.cpp` |
| `src/units/*.py` | `WfUnits.cpp` |
| `src/env/wildfire_env.py`, `observation.py`, `reward.py`, `recorder.py` | `WfEnv.cpp` |
| bridge messages, baselines 1 & 3 | `WfProtocol.cpp` |
| `src/contract.py` | `WfContract.h` (see `/contract-change`) |
| `configs/*.yaml` (sent as JSON) | `WfConfig.cpp/.h`: add every new key here, never hard-code it |

## Steps
1. Finish the Python change first, with its own tests green (`/physics-acceptance` for physics).
2. Port function by function, keeping the **same order of operations**. Reproduce NumPy's types: grids are stored as `float32`,
   maths is done in `float64`, and you cast exactly where Python casts (NEP 50: Python float + float32 array stays float32).
   Example already in the code: `progress = float(double(old) + rate * double(float(dt) + lead))`.
3. **New randomness?** C++ uses its own xoshiro256** generator, so it can never match NumPy's draws. Every new random
   feature must have a config switch that turns it off, and you add that switch to `DETERMINISTIC` in `tests/test_ue_core.py`.
4. Build and self-test: `uv run python scripts/build_ue_core.py --test`.
5. Parity: `uv run pytest tests/test_ue_core.py -q` (via the `test-runner` subagent). Must be 13+/13+ green.
6. **On a mismatch:** find the first differing minute and cell (step both envs side by side and compare every array:
   states, progress, ages, unit positions, obs, reward). Usual causes:
   - a float64/float32 cast in a different place;
   - iteration order (row-major vs set order);
   - an off-by-one in sub-step or minute counting;
   - a config key missing in `WfConfig`;
   - a random draw that isn't switched off.
   Fix the **C++**. Change Python only if Python is wrong, and then that's a physics change with its own §16 row.
7. Unreal-side files (`WildfireSimActor.cpp`, `WildfireBridgeServer.cpp`, `Private/View/*`) change only for API or view
   reasons, never for physics.
8. Add a parity test case if the change adds a new mechanism, e.g. a 16-neighbour fire, sensors or a new unit mode.
9. Update the Python ↔ C++ table in `docs/how-unreal-works.md` §4 and `docs/ARCHITECTURE.md` §5 if a file or function was added.
10. Same PR as the Python change. In the PR description write: "parity: N/N green, C++ self-tests M checks".

## Never
- merge a physics change with parity red or skipped "for later";
- edit `unreal/Wildfire/Source/WildfireSim` physics to match (retired; view code only);
- loosen a parity tolerance: parity is exact (0 differing cells).

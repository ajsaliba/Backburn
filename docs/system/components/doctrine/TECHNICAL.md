# DOCTRINE — technical reference

`src/baselines/{simple,line_ahead}.py` · `configs/baselines.yaml` · owner **B** · decisions D146 (line_ahead) ·
D162 (one responsibility per component) · checked against `perf/system-design-pass` on 2026-11-11. Deep dive: [`docs/how-eval-works.md`](../../../how-eval-works.md).

## Responsibilities
**Does:** policies with the agent's interface `policy(obs, mask, fleet, rng) -> int[26]`; each registers itself in the policy registry (`@register`, `src/policies.py`, D164);
`run_episode` helper.
**Does not:** read simulator internals (only the observation and the mask); learn.

## Code map
| Item | Role |
|---|---|
| `simple.py` `do_nothing` | every unit its no-op / stand-down mode |
| `simple.py` `random_policy` | uniform over allowed choices (mask) |
| `simple.py` `nearest_flames` | each unit → nearest burning sector; per-type mode |
| `line_ahead.py` `line_ahead` | head from the threat channel; hand crews LINE across the head; engines ATTACK flanks; helis DROP head/hot spot; drones SCAN |
| `_strategies.py` (D224) | private `nearest_air` (helicopters on the nearest flames, ground units stand down) and `nearest_ground` (engines + hand crews on the nearest flames, helicopters hold); drones scout in both. Strategies for COMMANDER's abstract MDP, not numbered baselines |
| `_doctrine.py` (D233) | private `doctrine`: nearest flames + the closest engine on every new fire (a separate fire footprint that still burns: spot fire, second ignition) + one engine and one helicopter on the village side when a village is within the fire's 30-min reach (threat channel). Numbers in `configs/baselines.yaml` `doctrine` (🔴). Fine-tune Phase 3 teacher candidate; on val-v2 it equals nearest (+0.0008), because those rules rarely trigger there |
| `__init__.py` | imports `simple`, then `line_ahead`, then `_strategies`, then `_doctrine`: the registry is complete and in table order whichever module is imported first |
| registered names | `do_nothing`, `random`, `nearest`, `line_ahead`, plus `nearest_air`, `nearest_ground` (D224) and `doctrine` (D233): look them up with `get_policy(name)` (`src/policies.py`); nothing imports a baseline function by name |

## Interfaces
`policy(obs: dict, mask: bool[875], fleet: list[UnitType], rng: np.random.Generator) -> int[26]`. Used by VERDICT
(`run_set.evaluate`), BEACON (live demos), `make_sample_episode.py`, benchmarks and the profiling tools.

## Diagrams
```mermaid
flowchart TB
  OBS["obs.grid (pooled) + mask"] --> HEAD["head direction:<br/>blocks with arrival ≤ head_horizon (threat ch. 9)"]
  HEAD --> HC["hand crews: LINE on the safe sector ahead of the head (+ 2 neighbours)"]
  HEAD --> EN["engines: ATTACK flank sectors, alternating sides"]
  HEAD --> HE["helicopters: DROP head sector / sector nearest the line"]
  OBS --> DR["drones: SCAN sector with most burning blocks"]
  HC --> ACT["int[26] (sector, mode) per slot"]
  EN --> ACT
  HE --> ACT
  DR --> ACT
```
`line_ahead` decides from the agent's own picture, so it is a fair opponent for COMMANDER.

```mermaid
sequenceDiagram
  participant V as VERDICT run_set
  participant P as DOCTRINE policy
  participant A as ARENA
  V->>A: reset(spec)  (frozen val scenario)
  loop until terminated or truncated
    A-->>P: obs, mask
    P-->>A: action int[26]
    A->>A: step (5 min)
  end
  A-->>V: info (burned_ha, value_lost, crews_caught, ...)
```
The same loop runs for every policy, on the same scenarios and simulator seeds.

## Data and state
Stateless functions except `line_ahead`'s per-episode memory of the current line (`keep_min` rule).

## Performance
`nearest` 0.7 ms per decision (2026-11-11 profile); negligible next to the env.

## Configuration
`configs/baselines.yaml` (`line_ahead.*`: head horizon, safety margin, `keep_min`, `heli_on_head`), owned by ALMANAC and
read through `read_config_file("baselines")` (D162).

## Tests
`tests/test_eval.py`, `tests/test_line_ahead.py`, `tests/test_containment.py`.

## Change recipe
New baseline → `@register("name")` on its function + one import line in `src/baselines/__init__.py` (D164), document in `docs/how-eval-works.md`, re-run the validation table; results only next
to the existing baselines.

## Known limits and next steps
The abstract MDP (value iteration / Q-learning, D224) is built in COMMANDER (`src/agents/_mdp.py`) on top of five
DOCTRINE strategies. On val-v2 (`experiments/20261124-1310_abstract_mdp`) it is still below `nearest` and
`line_ahead`. The optimisation baseline is planned (`PROJECT.md` §7).

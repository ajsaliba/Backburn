"""Abstract MDP over rule strategies: counted model → value iteration, and tabular Q-learning (PROJECT.md §6, D224).

    uv run python scripts/train_commander.py --mdp [--seed 0]
    → experiments/<stamp>_abstract_mdp/{config.yaml, seed.txt, commit.txt, sim.txt, model_counts.npz-free json,
                                        mdp_vi.json, mdp_q.json, q_rounds.json, results.json, RESULTS.md}

Why an abstract MDP: the real state (a 96 × 96 × 14 grid + 208 numbers) is far too large for a table, so the state is
reduced to a few BANDS read from the observation, and the action to a choice of WHICH RULE SCRIPT gives the next
decision's orders. Then the classic tabular methods of the course apply exactly:

  state  s = (fire size band, wind band, fire→village distance band, free units band, time band)   5·3·3·3·3 = 405
  action a = one of `mdp.strategies` (registered rule policies, e.g. nearest, line_ahead, nearest_air ...)
  reward r = the env's own reward of that decision (contract v3 terms), γ = GAMMA (0.99) per decision

1. Model: rollouts on TRAIN tiles with a uniformly random strategy at every decision; N(s, a, s') and the summed
   rewards are COUNTED → P̂(s'|s, a) = N(s, a, s') / N(s, a), R̂(s, a) = mean reward. A terminated episode (fire out or
   escaped) goes to one absorbing terminal state (value 0); the 6 h truncation does not (its next state is bootstrapped).
2. Value iteration on (P̂, R̂): V(s) ← max_a R̂(s,a) + γ Σ P̂(s'|s,a) V(s') until the largest change < `vi_tol`.
   Pairs (s, a) never seen get no value (not chosen); a state never seen plays the first strategy.
3. Q-learning (model-free, ε-greedy): rounds of episodes played in parallel workers with the round's Q table frozen
   (batched actors), then every transition in episode order updates Q(s,a) += α (r + γ max Q(s') − Q(s,a)).
   ε decays linearly from `q_eps_start` to `q_eps_end` over the rounds.
4. Both greedy tables and the baselines play the frozen evaluation set (`mdp.eval_set`, never a test set).

The abstraction loses information (where the fire is, which unit is where), so the tables can at best pick the right
rule for the situation; they cannot invent new orders. That is the point of the comparison with PPO.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from src.config import load_config, read_config_file
from src.contract import GAMMA, N_SLOTS, VEC_GLOBAL_FIELDS, VEC_UNIT_FIELDS, Channel
from src.env.wildfire_env import WildfireEnv
from src.experiments import new_run_dir
from src.parallel import single_threaded_workers
from src.policies import get_policy

_G = {name: i for i, name in enumerate(VEC_GLOBAL_FIELDS)}
_U = {name: i for i, name in enumerate(VEC_UNIT_FIELDS)}


# ---------------------------------------------------------------- abstraction
def _band(value: float, edges: list[float]) -> int:
    """Index of the band `value` falls in: edges are upper bounds, the last band is open."""
    return int(np.searchsorted(np.asarray(edges, dtype=float), value, side="right"))


def _sizes(m: dict) -> list[int]:
    """Number of bands per state feature (edges + 1; the time band is day · dusk · night)."""
    return [len(m["fire_ha_edges"]) + 1, len(m["wind_obs_edges"]) + 1, len(m["village_m_edges"]) + 1,
            len(m["free_units_edges"]) + 1, 3]  # fmt: skip


def _features(obs: dict, m: dict) -> list[int]:
    """The five bands of one observation (all read from what the agent sees, so a table can play from obs alone)."""
    grid, vec = obs["grid"], obs["vec"]
    burning = grid[Channel.BURNING] > 0.5
    fire_ha = (float(grid[Channel.BURNED].sum()) + float(burning.sum())) * m["block_ha"]
    wind = float(vec[_G["wind_speed"]])
    village = grid[Channel.VALUE] > m["village_value_min"]
    if burning.any() and village.any():
        fr, fc = np.nonzero(burning)
        vr, vc = np.nonzero(village)
        d2 = (fr[:, None] - vr[None, :]) ** 2 + (fc[:, None] - vc[None, :]) ** 2
        dist_m = float(np.sqrt(d2.min())) * m["block_m"]
    else:
        dist_m = float("inf")  # no village in sight (or no fire): the far band
    free = 0
    for slot in range(N_SLOTS):
        base = len(VEC_GLOBAL_FIELDS) + slot * len(VEC_UNIT_FIELDS)
        idle = vec[base + _U["status_idle"]] > 0.5 or vec[base + _U["status_waiting"]] > 0.5
        free += int(vec[base + _U["available"]] > 0.5 and idle)
    night, to_dark = vec[_G["night"]] > 0.5, float(vec[_G["min_to_dark"]])
    time_band = 2 if night else (1 if to_dark < m["dusk_obs"] else 0)
    return [_band(fire_ha, m["fire_ha_edges"]), _band(wind, m["wind_obs_edges"]),
            _band(dist_m, m["village_m_edges"]), _band(free, m["free_units_edges"]), time_band]  # fmt: skip


def _state(obs: dict, m: dict) -> int:
    """One integer per abstract state (row-major over the bands)."""
    return int(np.ravel_multi_index(_features(obs, m), _sizes(m)))


def _n_states(m: dict) -> int:
    return int(np.prod(_sizes(m)))


# ---------------------------------------------------------------- rollouts (worker processes)
_W: dict = {}


def _spec_split(cfg: dict, tile_id: str) -> str:
    """The split of a frozen entry's tile, from the config (configs/tiles.yaml is authoritative; bank tiles = train).

    Frozen val entries also use windows of the real train tiles (chouf_01, akkar_01), and an env opens only its own
    split, so each entry is played by the env of its tile's split."""
    return cfg["tiles"]["tiles"].get(tile_id, {}).get("split", "train")


def _env_for(split: str) -> WildfireEnv:
    """One env per split per process, created on first use (tiles load once)."""
    if split not in _W["envs"]:
        _W["envs"][split] = WildfireEnv(split=split, map_source="tiles")
    return _W["envs"][split]


def _worker_init(split: str) -> None:
    """Worker process: one thread, the rule policies looked up once, envs per split on first use."""
    single_threaded_workers()
    _W["envs"], _W["default"] = {}, split
    _W["m"] = read_config_file("training")["mdp"]
    _W["rules"] = [get_policy(name) for name in _W["m"]["strategies"]]


def _episode(job: dict) -> dict:
    """One episode. job: seed, how ("random" | "greedy" | "eps" | "rule"), q (table) / eps / rule, spec (eval).

    Returns the transitions (s, a, r, s', terminated) of every decision and the outcome."""
    m, rules = _W["m"], _W["rules"]
    split = _spec_split(load_config(), job["spec"]["tile"]) if "spec" in job else _W["default"]
    env = _env_for(split)
    rng = np.random.default_rng(job["seed"])
    opts = {"spec": job["spec"]} if "spec" in job else {}
    obs, _ = env.reset(seed=job["seed"], options=opts)
    q = np.asarray(job["q"]) if "q" in job else None
    fixed = get_policy(job["rule"]) if job["how"] == "rule" else None
    trans, total, done, info = [], 0.0, False, {}
    while not done:
        s = _state(obs, m)
        if fixed is not None:
            a, action = -1, fixed(obs, env.action_masks(), env.fleet, rng)
        else:
            explore = job["how"] == "random" or (job["how"] == "eps" and rng.random() < job["eps"])
            a = int(rng.integers(len(rules))) if explore else int(np.argmax(q[s]))
            action = rules[a](obs, env.action_masks(), env.fleet, rng)
        obs, r, te, tr, info = env.step(action)
        trans.append((s, a, float(r), _state(obs, m), bool(te)))
        total, done = total + float(r), te or tr
    return {"trans": trans, "return": total, "burned_ha": float(info["burned_ha"]),
            "escaped": bool(info["escaped"]), "fire_out": bool(info["fire_out"])}  # fmt: skip


class _Runner:
    """Episodes in worker processes, with a FRESH pool after about `max_tasks_per_child` episodes per worker.

    Why: a worker holds every tile of its split and the route memo grows with every episode; 12 long-lived workers ran
    a 16 GB laptop out of memory (2026-11-24). The standard library's own `max_tasks_per_child` hung on Windows
    (Python 3.11, the pool stopped after replacing workers), so the whole pool is replaced between batches instead."""

    def __init__(self, split: str, m: dict):
        self._split, self._m = split, m
        self._limit = m["workers"] * m["max_tasks_per_child"]
        self._ex: ProcessPoolExecutor | None = None
        self._used = 0

    def run(self, jobs: list[dict]) -> list[dict]:
        out: list[dict] = []
        for start in range(0, len(jobs), self._limit):
            batch = jobs[start : start + self._limit]
            if self._ex is None or self._used + len(batch) > self._limit:
                self.close()
                self._ex = ProcessPoolExecutor(
                    self._m["workers"], initializer=_worker_init, initargs=(self._split,)
                )
                self._used = 0
            out += list(self._ex.map(_episode, batch, chunksize=2))
            self._used += len(batch)
        return out

    def close(self) -> None:
        if self._ex is not None:
            self._ex.shutdown(wait=True)
            self._ex = None


# ---------------------------------------------------------------- model + value iteration
def _count(episodes: list[dict], n_s: int, n_a: int) -> tuple[np.ndarray, np.ndarray]:
    """Counts N[s, a, s'] (s' = n_s is the terminal state) and reward sums Rsum[s, a]."""
    counts, rsum = np.zeros((n_s, n_a, n_s + 1)), np.zeros((n_s, n_a))
    for ep in episodes:
        for s, a, r, s2, term in ep["trans"]:
            counts[s, a, n_s if term else s2] += 1
            rsum[s, a] += r
    return counts, rsum


def _value_iteration(
    counts: np.ndarray, rsum: np.ndarray, gamma: float, tol: float
) -> tuple[np.ndarray, np.ndarray, int]:
    """V*, Q* on the counted model. Unseen (s, a) get −inf in Q (never chosen); the terminal state has value 0."""
    n_sa = counts.sum(axis=2)
    seen = n_sa > 0
    p = np.where(seen[..., None], counts / np.maximum(n_sa, 1)[..., None], 0.0)
    r = np.where(seen, rsum / np.maximum(n_sa, 1), 0.0)
    v = np.zeros(counts.shape[0] + 1)
    for sweep in range(1, 100_000):
        q = r + gamma * p @ v
        q = np.where(seen, q, -np.inf)
        new = np.where(seen.any(axis=1), q.max(axis=1), 0.0)
        delta = float(np.max(np.abs(new - v[:-1])))
        v[:-1] = new
        if delta < tol:
            return v[:-1], q, sweep
    return v[:-1], q, sweep


def _greedy(q: np.ndarray) -> list[int]:
    """Best strategy per state; a state with no finite value plays strategy 0 (the first in `mdp.strategies`)."""
    finite = np.isfinite(q)
    return [
        int(np.argmax(np.where(finite[s], q[s], -np.inf))) if finite[s].any() else 0 for s in range(len(q))
    ]


# ---------------------------------------------------------------- tables as policies (loader, D224)
def _save_table(path: Path, kind: str, m: dict, q: np.ndarray, extra: dict) -> None:
    table = {"kind": kind, "strategies": m["strategies"], "mdp": m, "policy": _greedy(q),
             "q": np.where(np.isfinite(q), q, None).tolist(), **extra}  # fmt: skip
    path.write_text(json.dumps(table), encoding="utf-8")


def _table_policy(path: Path):
    """A saved table → policy(obs, mask, fleet, rng): read the bands, play that state's strategy (src.agents.loader)."""
    table = json.loads(Path(path).read_text(encoding="utf-8"))
    m, best = table["mdp"], table["policy"]
    rules = [get_policy(name) for name in table["strategies"]]

    def policy(obs: dict, mask: np.ndarray, fleet: list, rng: np.random.Generator) -> np.ndarray:
        return rules[best[_state(obs, m)]](obs, mask, fleet, rng)

    return policy


# ---------------------------------------------------------------- the whole recipe
def _ci(values: list[float], seed: int) -> list[float]:
    """95 % bootstrap interval of the mean (2,000 resamples)."""
    x, rng = np.asarray(values), np.random.default_rng(seed)
    means = rng.choice(x, size=(2000, len(x))).mean(axis=1)
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


def _evaluate(run_dir: Path, m: dict, seed: int) -> dict:
    """The two tables and the baselines on the frozen evaluation set (same entries, same seeds)."""
    if "test" in m["eval_set"]:
        raise ValueError("the abstract MDP is never evaluated on a test set (hard rule 2)")
    specs = read_config_file(f"{m['eval_set']}_set")["scenarios"]
    players = {"mdp_vi": run_dir / "mdp_vi.json", "mdp_q": run_dir / "mdp_q.json"}
    jobs = []
    for name in list(players) + list(m["eval_baselines"]):
        for spec in specs:
            job = {"seed": spec["sim_seed"], "spec": spec, "name": name, "how": "rule"}
            job["rule"] = f"mdp:{players[name].as_posix()}" if name in players else name
            jobs.append(job)
    runner = _Runner("val", m)
    try:
        outs = runner.run(jobs)
    finally:
        runner.close()
    rows = {}
    for job, out in zip(jobs, outs, strict=True):
        rows.setdefault(job["name"], []).append(out)
    table = {}
    for name, eps in rows.items():
        ret = [e["return"] for e in eps]
        table[name] = {"n": len(eps), "return_mean": float(np.mean(ret)), "ci95": _ci(ret, seed),
                       "burned_ha_mean": float(np.mean([e["burned_ha"] for e in eps])),
                       "escape_rate": float(np.mean([e["escaped"] for e in eps])),
                       "fire_out_rate": float(np.mean([e["fire_out"] for e in eps]))}  # fmt: skip
    return table


def _run_mdp(seed: int = 0) -> Path:
    """Model rollouts → value iteration; Q-learning rounds; evaluation. Returns the run folder."""
    cfg = load_config()
    m = read_config_file("training")["mdp"]
    cfg["training_mdp"] = m
    run_dir = new_run_dir("abstract_mdp", cfg, seed)
    n_s, n_a = _n_states(m), len(m["strategies"])
    rng = np.random.default_rng(seed)
    runner = _Runner("train", m)
    try:
        # 1. the counted model (uniform random strategy at every decision)
        jobs = [{"seed": int(s), "how": "random"} for s in rng.integers(2**31, size=m["model_episodes"])]
        model_eps = runner.run(jobs)
        counts, rsum = _count(model_eps, n_s, n_a)
        v, q_vi, sweeps = _value_iteration(counts, rsum, GAMMA, m["vi_tol"])
        n_sa = counts.sum(axis=2)
        coverage = {"states_seen": int((n_sa.sum(axis=1) > 0).sum()), "states": n_s,
                    "pairs_seen": int((n_sa > 0).sum()), "pairs": n_s * n_a,
                    "transitions": int(n_sa.sum()), "vi_sweeps": sweeps}  # fmt: skip
        _save_table(run_dir / "mdp_vi.json", "value_iteration", m, q_vi, {"coverage": coverage})
        print(f"[mdp] model counted, value iteration done: {coverage}", flush=True)
        # 2. Q-learning, ε-greedy, batched actors
        q, rounds = np.zeros((n_s, n_a)), []
        for k in range(m["q_rounds"]):
            frac = k / max(m["q_rounds"] - 1, 1)
            eps = m["q_eps_start"] + (m["q_eps_end"] - m["q_eps_start"]) * frac
            jobs = [{"seed": int(s), "how": "eps", "eps": eps, "q": q.tolist()}
                    for s in rng.integers(2**31, size=m["q_episodes_per_round"])]  # fmt: skip
            eps_out = runner.run(jobs)
            for ep in eps_out:
                for s, a, r, s2, term in ep["trans"]:
                    target = r + (0.0 if term else GAMMA * q[s2].max())
                    q[s, a] += m["q_alpha"] * (target - q[s, a])
            rounds.append(
                {"round": k, "eps": eps, "return_mean": float(np.mean([e["return"] for e in eps_out]))}
            )
            print(f"[mdp] Q-learning round {k + 1}/{m['q_rounds']}: {rounds[-1]}", flush=True)
        (run_dir / "q_rounds.json").write_text(json.dumps(rounds, indent=1), encoding="utf-8")
        _save_table(run_dir / "mdp_q.json", "q_learning", m, q, {"rounds": rounds})
    finally:
        runner.close()
    # 3. evaluation next to the baselines
    print("[mdp] evaluating the tables and the baselines", flush=True)
    table = _evaluate(run_dir, m, seed)
    agree = float(np.mean(np.array(_greedy(q_vi)) == np.array(_greedy(q))))
    results = {"coverage": coverage, "q_rounds": rounds, "vi_q_policy_agreement": agree, "eval": table,
               "eval_set": m["eval_set"], "strategies": m["strategies"],
               "vi_strategy_use": np.bincount(_greedy(q_vi), minlength=n_a).tolist(),
               "q_strategy_use": np.bincount(_greedy(q), minlength=n_a).tolist()}  # fmt: skip
    (run_dir / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    lines = [f"# Abstract MDP · eval on {m['eval_set']} ({len(read_config_file(m['eval_set'] + '_set')['scenarios'])} "
             "scenarios)", "", f"States seen {coverage['states_seen']}/{n_s}, (s, a) pairs seen "
             f"{coverage['pairs_seen']}/{n_s * n_a}, {coverage['transitions']:,} counted transitions, VI "
             f"{sweeps} sweeps; VI and Q pick the same strategy in {agree:.0%} of the states.", "",
             "| policy | return (95 % CI) | burned ha | escape | out |", "|---|---|---|---|---|"]  # fmt: skip
    for name, row in sorted(table.items(), key=lambda kv: -kv[1]["return_mean"]):
        lines.append(f"| {name} | {row['return_mean']:.3f} ({row['ci95'][0]:.3f} … {row['ci95'][1]:.3f}) | "
                     f"{row['burned_ha_mean']:.1f} | {row['escape_rate']:.0%} | {row['fire_out_rate']:.0%} |")  # fmt: skip
    (run_dir / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return run_dir

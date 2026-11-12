"""COMMANDER: the training component lands here (planned, D168). This package holds no code yet, on purpose.

The previous training code (RELAY workers, compact observations, the smoke-test network, the PPO loader) was removed
so the training component can be designed from scratch. What it plugs into already exists and is tested:

    WildfireEnv (src/env/wildfire_env.py)      Gymnasium env: obs, action_masks(), reward, terminated/truncated
    configs/*.yaml via src/config.py           every number, overridable per run (load_config(overrides))
    new_run_dir (src/experiments.py)           experiments/<run>/ with config, seed, commit, sim version (hard rule 3)
    single_threaded_workers (src/parallel.py)  call before starting worker processes, or Windows runs out of memory
    LOADERS (src/policies.py)                  one line "<prefix>": "src.agents.<module>:<function>" turns a saved
                                               model into a policy; run_set, the live server and the recorder then
                                               play it exactly like a rule baseline ("<prefix>:<path>")

What this component may import is declared in docs/system/components.yaml (`commander.depends_on`) and checked by
scripts/check_architecture.py: the environment, the configs, the run folders, the contract and the worker setting;
never src/units, src/fire or src/mapprep (the learner sees observations, masks and rewards only).
Step-by-step guide: docs/system/EXTENDING.md §4.
"""

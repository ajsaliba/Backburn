"""COMMANDER: the learner (D207). Trains the policy that gives every unit its order, and hands it back as a policy.

    network.py   SectorCNN: grid → conv → one cell per sector, + vec → features for the actor and the critic
    bc.py        behaviour cloning: record a rule baseline (the teacher), fit actor + critic to it
    train.py     train(seed): run folder → BC warm start → MaskablePPO through the curriculum → model.zip + checks
    loader.py    load_policy(path): saved model → policy(obs, mask, fleet, rng), LOADERS["ppo"] in src/policies.py
    entry        scripts/train_commander.py · settings configs/training.yaml (via ALMANAC)

What it plugs into (all public interfaces, nothing else):
    WildfireEnv (src/env/wildfire_env.py)      Gymnasium env: obs, action_masks(), reward, terminated/truncated
    load_config / read_config_file (ALMANAC)   simulator config + configs/training.yaml
    new_run_dir (src/experiments.py)           experiments/<run>/ with config, seed, commit, sim version (hard rule 3)
    single_threaded_workers (src/parallel.py)  one BLAS thread per worker, before workers start
    get_policy / Policy (src/policies.py)      the teacher for behaviour cloning, and the way a model re-enters

The learner sees observations, masks and rewards only: it never imports src/units, src/fire or src/mapprep
(docs/system/components.yaml `commander.depends_on`, checked by scripts/check_architecture.py).
How it works, step by step: docs/how-training-works.md.
"""

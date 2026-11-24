# Abstract MDP · eval on val_v2 (60 scenarios)

States seen 398/405, (s, a) pairs seen 1849/2025, 25,037 counted transitions, VI 1526 sweeps; VI and Q pick the same strategy in 24% of the states.

| policy | return (95 % CI) | burned ha | escape | out |
|---|---|---|---|---|
| nearest | -1.085 (-1.690 … -0.590) | 28.5 | 0% | 68% |
| line_ahead | -1.177 (-1.848 … -0.626) | 30.2 | 0% | 70% |
| mdp_q | -1.549 (-2.281 … -0.941) | 34.5 | 0% | 48% |
| mdp_vi | -1.906 (-2.653 … -1.251) | 40.9 | 0% | 42% |
| do_nothing | -2.645 (-3.395 … -1.929) | 49.3 | 0% | 3% |

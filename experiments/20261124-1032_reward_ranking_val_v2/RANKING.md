# Reward ranking check · val_v2 · 60 scenarios · commit a7f7f44

| policy | n | return (95 % CI) | std | escape | out | burned ha | flight min |
|---|---|---|---|---|---|---|---|
| line_ahead | 60 | -1.177 (-1.848 … -0.626) | 2.496 | 0% | 70% | 30.2 | 123 |
| nearest | 60 | -1.085 (-1.690 … -0.590) | 2.249 | 0% | 68% | 28.5 | 125 |
| random | 60 | -2.742 (-3.503 … -2.019) | 2.958 | 0% | 3% | 49.2 | 211 |
| do_nothing | 60 | -2.645 (-3.395 … -1.929) | 2.935 | 0% | 3% | 49.3 | 0 |
| spam_heli | 60 | -2.657 (-3.410 … -1.948) | 2.951 | 0% | 5% | 48.5 | 131 |

Return breakdown (mean per episode, reward units):

| policy | burning_cells | crew_caught | escape | fire_out_bonus | heli_flight_min | value_lost | village_exposure |
|---|---|---|---|---|---|---|---|
| line_ahead | -0.248 | -0.002 | 0.000 | 0.028 | -0.061 | -0.648 | -0.245 |
| nearest | -0.228 | -0.002 | 0.000 | 0.027 | -0.062 | -0.621 | -0.199 |
| random | -0.455 | 0.000 | 0.000 | 0.001 | -0.106 | -1.233 | -0.950 |
| do_nothing | -0.457 | 0.000 | 0.000 | 0.001 | 0.000 | -1.236 | -0.954 |
| spam_heli | -0.448 | 0.000 | 0.000 | 0.002 | -0.065 | -1.212 | -0.934 |

Checks:

- FAIL: line_ahead ≥ nearest
- PASS: nearest > random
- FAIL: random > do_nothing
- PASS: spam_heli < nearest

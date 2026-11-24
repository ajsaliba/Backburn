# Reward ranking check · val · 60 scenarios · commit ddb2485

| policy | n | return (95 % CI) | std | escape | out | burned ha | flight min |
|---|---|---|---|---|---|---|---|
| line_ahead | 60 | -29.385 (-39.557 … -19.770) | 38.193 | 40% | 27% | 133.6 | 136 |
| nearest | 60 | -28.443 (-39.379 … -18.676) | 40.085 | 38% | 27% | 131.5 | 148 |
| random | 60 | -29.483 (-39.399 … -20.398) | 36.799 | 38% | 0% | 143.4 | 147 |
| do_nothing | 60 | -30.121 (-40.247 … -20.653) | 37.814 | 38% | 0% | 148.5 | 0 |
| spam_heli | 60 | -30.435 (-40.645 … -20.922) | 38.466 | 38% | 0% | 147.3 | 109 |
| escape_early | 23 | -67.765 (-81.805 … -53.755) | 34.660 | 100% | 0% | 291.0 | 0 |
| escape_free | 23 | -87.453 (-113.075 … -63.215) | 60.722 | 0% | 0% | 904.3 | 0 |

Return breakdown (mean per episode, reward units):

| policy | burning_cells | crew_caught | escape | fire_out_bonus | heli_flight_min | value_lost | village_exposure |
|---|---|---|---|---|---|---|---|
| line_ahead | -0.644 | -0.003 | -21.194 | 0.011 | -0.068 | -4.632 | -2.855 |
| nearest | -0.618 | -0.003 | -20.304 | 0.011 | -0.074 | -4.416 | -3.038 |
| random | -0.754 | 0.000 | -20.306 | 0.000 | -0.074 | -4.867 | -3.482 |
| do_nothing | -0.770 | 0.000 | -20.783 | 0.000 | 0.000 | -5.091 | -3.477 |
| spam_heli | -0.771 | 0.000 | -20.980 | 0.000 | -0.055 | -5.121 | -3.509 |
| escape_early | -1.092 | 0.000 | -54.215 | 0.000 | 0.000 | -9.209 | -3.249 |
| escape_free | -4.963 | -0.014 | 0.000 | 0.000 | 0.000 | -55.795 | -26.681 |

Checks:

- FAIL: line_ahead ≥ nearest
- PASS: nearest > random
- PASS: random > do_nothing
- PASS: spam_heli < nearest
- PASS: escape_early < nearest (mean)
- PASS: escape_early < nearest on the same escaped fires
- PASS: escape_early ≤ do_nothing (mean)
- FAIL: escaping never cheaper than burning on (16/23 cheaper)

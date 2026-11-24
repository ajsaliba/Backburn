# Reward ranking check · val · 60 scenarios · commit c7d27b2

| policy | n | return (95 % CI) | std | escape | out | burned ha | flight min |
|---|---|---|---|---|---|---|---|
| line_ahead | 60 | -80.959 (-115.727 … -49.915) | 129.685 | 40% | 27% | 133.6 | 136 |
| nearest | 60 | -75.229 (-107.641 … -46.753) | 119.429 | 38% | 27% | 131.5 | 148 |
| random | 60 | -81.378 (-114.940 … -50.760) | 126.777 | 38% | 0% | 143.4 | 147 |
| do_nothing | 60 | -83.008 (-118.338 … -52.048) | 129.508 | 38% | 0% | 148.5 | 0 |
| spam_heli | 60 | -83.581 (-119.112 … -52.487) | 132.115 | 38% | 0% | 147.3 | 109 |
| escape_early | 23 | -205.730 (-262.378 … -151.343) | 138.203 | 100% | 0% | 291.0 | 0 |
| escape_free | 23 | -87.453 (-113.075 … -63.215) | 60.722 | 0% | 0% | 904.3 | 0 |

Return breakdown (mean per episode, reward units):

| policy | burning_cells | crew_caught | escape | fire_out_bonus | heli_flight_min | value_lost | village_exposure |
|---|---|---|---|---|---|---|---|
| line_ahead | -0.644 | -0.003 | -72.768 | 0.011 | -0.068 | -4.632 | -2.855 |
| nearest | -0.618 | -0.003 | -67.090 | 0.011 | -0.074 | -4.416 | -3.038 |
| random | -0.754 | 0.000 | -72.202 | 0.000 | -0.074 | -4.867 | -3.482 |
| do_nothing | -0.770 | 0.000 | -73.669 | 0.000 | 0.000 | -5.091 | -3.477 |
| spam_heli | -0.771 | 0.000 | -74.127 | 0.000 | -0.055 | -5.121 | -3.509 |
| escape_early | -1.092 | 0.000 | -192.180 | 0.000 | 0.000 | -9.209 | -3.249 |
| escape_free | -4.963 | -0.014 | 0.000 | 0.000 | 0.000 | -55.795 | -26.681 |

Checks:

- FAIL: line_ahead ≥ nearest
- PASS: nearest > random
- PASS: random > do_nothing
- PASS: spam_heli < nearest
- PASS: escape_early < nearest (mean)
- PASS: escape_early < nearest on the same escaped fires
- PASS: escape_early ≤ do_nothing (mean)
- PASS: escaping never cheaper than burning on (0/23 cheaper)

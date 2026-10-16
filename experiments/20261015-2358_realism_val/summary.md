# Realism audit — validation set (60 frozen scenarios)

## A1 lean of the fire (do-nothing)

### At 1 h (53 fires with a measurable lean)

| group | n | within ±60° of expected | median |error| | within ±60° of ROS head (area) |
|---|---|---|---|---|
| φw > φs (wind dominates) | 48 | 96% | 10° | 100% |
| φs > φw (slope dominates) | 5 | 100% | 29° | 100% |
| wind < 4 m/s | 6 | 83% | 30° | 100% |
| wind 4–8 m/s | 13 | 92% | 10° | 100% |
| wind ≥ 8 m/s | 34 | 100% | 8° | 100% |
| φs/φw < 0.25 | 35 | 100% | 8° | 100% |
| φs/φw 0.25–1 | 13 | 85% | 24° | 100% |
| φs/φw ≥ 1 | 5 | 100% | 29° | 100% |
| all | 53 | 96% | 11° | 100% |

Cases outside ±60° at 1 h:

| scenario | wind m/s | φw / φs | dominant | lean | expected | error | explanation |
|---|---|---|---|---|---|---|---|
| val_bentael_01_00 | 3.7 | 3.3 / 3.2 | wind | 326° | 235° | +91° | lean agrees with the ROS head direction summed over the burned area (+20°): terrain/fuel across the area differ from the ignition cell; slope nearly as strong as wind (φs/φw = 0.95); lean vs upslope -92°; small fire (9 cells): centroid noise |
| val_bentael_01_14 | 4.0 | 2.3 / 1.8 | wind | 333° | 271° | +63° | lean agrees with the ROS head direction summed over the burned area (-39°): terrain/fuel across the area differ from the ignition cell; slope nearly as strong as wind (φs/φw = 0.79); lean vs upslope -89°; small fire (4 cells): centroid noise |

### At 3 h (60 fires with a measurable lean)

| group | n | within ±60° of expected | median |error| | within ±60° of ROS head (area) |
|---|---|---|---|---|
| φw > φs (wind dominates) | 51 | 96% | 15° | 88% |
| φs > φw (slope dominates) | 9 | 89% | 23° | 100% |
| wind < 4 m/s | 10 | 70% | 30° | 80% |
| wind 4–8 m/s | 16 | 100% | 13° | 94% |
| wind ≥ 8 m/s | 34 | 100% | 13° | 91% |
| φs/φw < 0.25 | 35 | 100% | 11° | 89% |
| φs/φw 0.25–1 | 16 | 88% | 20° | 88% |
| φs/φw ≥ 1 | 9 | 89% | 23° | 100% |
| all | 60 | 95% | 16° | 90% |

Cases outside ±60° at 3 h:

| scenario | wind m/s | φw / φs | dominant | lean | expected | error | explanation |
|---|---|---|---|---|---|---|---|
| val_bentael_01_00 | 3.7 | 3.3 / 3.2 | wind | 16° | 235° | +141° | slope nearly as strong as wind (φs/φw = 0.95); lean vs upslope -42° |
| val_bentael_01_02 | 3.0 | 5.0 / 2.5 | wind | 97° | 28° | +70° | UNEXPLAINED — inspect |
| val_bentael_01_08 | 2.5 | 2.2 / 2.5 | slope | 95° | 174° | -79° | lean agrees with the ROS head direction summed over the burned area (+4°): terrain/fuel across the area differ from the ignition cell |

## A3 difficulty profile

### do_nothing (n = 60)

| group | n | burned ha 1 h (med / p90) | 3 h | 6 h | fires out | reach window edge | edge time med (min) | first drop med (min) | first crew work med (min) |
|---|---|---|---|---|---|---|---|---|---|
| all | 60 | 4 / 53 | 22 / 249 | 66 / 450 | 0% | 43% | 110 | — (0/60) | — (0/60) |
| moisture very_dry | 21 | 16 / 79 | 109 / 462 | 275 / 726 | 0% | 62% | 102 | — (0/21) | — (0/21) |
| moisture dry | 24 | 2 / 38 | 18 / 155 | 59 / 291 | 0% | 46% | 197 | — (0/24) | — (0/24) |
| moisture moderate | 15 | 0 / 14 | 3 / 56 | 10 / 125 | 0% | 13% | 98 | — (0/15) | — (0/15) |
| wind < 4 m/s | 10 | 0 / 6 | 5 / 29 | 14 / 106 | 0% | 10% | 9 | — (0/10) | — (0/10) |
| wind 4–8 m/s | 16 | 3 / 18 | 11 / 137 | 37 / 278 | 0% | 31% | 216 | — (0/16) | — (0/16) |
| wind ≥ 8 m/s | 34 | 10 / 77 | 74 / 367 | 189 / 672 | 0% | 59% | 102 | — (0/34) | — (0/34) |
| day start (06–18) | 29 | 16 / 81 | 95 / 396 | 215 / 650 | 0% | 66% | 106 | — (0/29) | — (0/29) |
| night start | 31 | 1 / 17 | 9 / 97 | 35 / 275 | 0% | 23% | 154 | — (0/31) | — (0/31) |

### nearest (n = 60)

| group | n | burned ha 1 h (med / p90) | 3 h | 6 h | fires out | reach window edge | edge time med (min) | first drop med (min) | first crew work med (min) |
|---|---|---|---|---|---|---|---|---|---|
| all | 60 | 2 / 50 | 11 / 212 | 31 / 442 | 42% | 37% | 104 | 30 (30/60) | 29 (60/60) |
| moisture very_dry | 21 | 15 / 80 | 90 / 447 | 272 / 694 | 19% | 62% | 109 | 28 (10/21) | 27 (21/21) |
| moisture dry | 24 | 1 / 36 | 4 / 149 | 11 / 248 | 50% | 29% | 98 | 30 (14/24) | 28 (24/24) |
| moisture moderate | 15 | 0 / 11 | 0 / 54 | 0 / 120 | 60% | 13% | 102 | 34 (6/15) | 31 (15/15) |
| wind < 4 m/s | 10 | 0 / 5 | 0 / 19 | 0 / 61 | 70% | 10% | 9 | 30 (3/10) | 28 (10/10) |
| wind 4–8 m/s | 16 | 1 / 17 | 4 / 130 | 11 / 260 | 50% | 25% | 218 | 28 (8/16) | 28 (16/16) |
| wind ≥ 8 m/s | 34 | 8 / 77 | 45 / 337 | 120 / 670 | 29% | 50% | 98 | 30 (19/34) | 29 (34/34) |
| day start (06–18) | 29 | 12 / 82 | 66 / 394 | 189 / 650 | 31% | 55% | 104 | 29 (26/29) | 29 (29/29) |
| night start | 31 | 0 / 15 | 0 / 67 | 0 / 272 | 52% | 19% | 139 | 138 (4/31) | 29 (31/31) |

### Do decisions still matter? (do-nothing vs nearest-flames, same scenario)

| class | share | meaning |
|---|---|---|
| fire goes out on its own | 0% | only cost and speed can differ |
| nearest-flames puts it out, do-nothing doesn't | 42% | decisions decide the outcome |
| neither puts it out, nearest-flames saves ≥ 10 % value | 23% | decisions matter partly |
| neither puts it out, nearest within ±5–10 % | 35% | little room for decisions (by this baseline) |
| nearest-flames loses > 5 % more than do-nothing | 0% | bad decisions hurt |

Scenario ids per class: {"self_out": [], "contained_by_nearest": ["val_bentael_01_00", "val_bentael_01_01", "val_bentael_01_02", "val_bentael_01_03", "val_bentael_01_06", "val_bentael_01_08", "val_bentael_01_09", "val_bentael_01_11", "val_bentael_01_13", "val_bentael_01_14", "val_bentael_01_17", "val_bentael_01_20", "val_bentael_01_21", "val_bentael_01_26", "val_bentael_01_29", "val_bentael_01_31", "val_bentael_01_32", "val_bentael_01_33", "val_bentael_01_35", "val_bentael_01_36", "val_bentael_01_37", "val_chouf_01_02", "val_chouf_01_08", "val_akkar_01_00", "val_akkar_01_05"], "nearest_saves_10pct": ["val_bentael_01_04", "val_bentael_01_07", "val_bentael_01_10", "val_bentael_01_12", "val_bentael_01_15", "val_bentael_01_22", "val_bentael_01_23", "val_bentael_01_27", "val_bentael_01_30", "val_bentael_01_38", "val_bentael_01_39", "val_chouf_01_06", "val_akkar_01_02", "val_akkar_01_04"], "hopeless": ["val_bentael_01_05", "val_bentael_01_16", "val_bentael_01_18", "val_bentael_01_19", "val_bentael_01_24", "val_bentael_01_25", "val_bentael_01_28", "val_bentael_01_34", "val_chouf_01_00", "val_chouf_01_01", "val_chouf_01_03", "val_chouf_01_04", "val_chouf_01_05", "val_chouf_01_07", "val_chouf_01_09", "val_akkar_01_01", "val_akkar_01_03", "val_akkar_01_06", "val_akkar_01_07", "val_akkar_01_08", "val_akkar_01_09"], "nearest_worse": []}

Per moisture class (counts): {"very_dry": {"self_out": 0, "contained_by_nearest": 4, "nearest_saves_10pct": 5, "hopeless": 12, "nearest_worse": 0}, "dry": {"self_out": 0, "contained_by_nearest": 12, "nearest_saves_10pct": 6, "hopeless": 6, "nearest_worse": 0}, "moderate": {"self_out": 0, "contained_by_nearest": 9, "nearest_saves_10pct": 3, "hopeless": 3, "nearest_worse": 0}}

# Controllability gate — 20261110-2117_eval_val_crew_size12_gate

Medium scenarios (n = 30, chosen with do-nothing only): val_bentael_01_05, val_bentael_01_26, val_bentael_01_00, val_bentael_01_14, val_akkar_01_05, val_bentael_01_33, val_chouf_01_02, val_bentael_01_02, val_bentael_01_29, val_bentael_01_06, val_bentael_01_25, val_bentael_01_07, val_bentael_01_04, val_bentael_01_15, val_bentael_01_20, val_bentael_01_16, val_bentael_01_28, val_bentael_01_38, val_akkar_01_04, val_bentael_01_22, val_chouf_01_05, val_chouf_01_09, val_bentael_01_12, val_akkar_01_08, val_bentael_01_36, val_bentael_01_23, val_akkar_01_02, val_chouf_01_03, val_bentael_01_03, val_akkar_01_03
Contained = not escaped and ≤ 1.0 ha growth in the last hour (or out).

| Policy | n | Contained | Escaped | Fires out | Burned ha | Crews caught |
|---|---|---|---|---|---|---|
| do_nothing | 30 | 0% [0%, 0%] | 30% | 0% | 151.3 [116.4, 196.8] | 0.00 per episode |
| nearest | 30 | 13% [3%, 27%] | 27% | 10% | 121.4 [89.9, 160.0] | 0.37 per episode |
| line_ahead | 30 | 13% [3%, 27%] | 27% | 10% | 131.6 [96.8, 174.9] | 0.23 per episode |

**STOP: line_ahead contains 13% < 40% of medium fires (too hard)**

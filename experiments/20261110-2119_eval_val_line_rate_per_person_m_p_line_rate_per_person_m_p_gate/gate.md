# Controllability gate — 20261110-2119_eval_val_line_rate_per_person_m_p_line_rate_per_person_m_p_gate

Medium scenarios (n = 30, chosen with do-nothing only): val_bentael_01_05, val_bentael_01_26, val_bentael_01_00, val_bentael_01_14, val_akkar_01_05, val_bentael_01_33, val_chouf_01_02, val_bentael_01_02, val_bentael_01_29, val_bentael_01_06, val_bentael_01_25, val_bentael_01_07, val_bentael_01_04, val_bentael_01_15, val_bentael_01_20, val_bentael_01_16, val_bentael_01_28, val_bentael_01_38, val_akkar_01_04, val_bentael_01_22, val_chouf_01_05, val_chouf_01_09, val_bentael_01_12, val_akkar_01_08, val_bentael_01_36, val_bentael_01_23, val_akkar_01_02, val_chouf_01_03, val_bentael_01_03, val_akkar_01_03
Contained = not escaped and ≤ 1.0 ha growth in the last hour (or out).

| Policy | n | Contained | Escaped | Fires out | Burned ha | Crews caught |
|---|---|---|---|---|---|---|
| do_nothing | 30 | 0% [0%, 0%] | 30% | 0% | 151.3 [116.4, 196.8] | 0.00 per episode |
| nearest | 30 | 13% [3%, 27%] | 27% | 10% | 124.2 [90.5, 166.3] | 0.37 per episode |
| line_ahead | 30 | 13% [3%, 27%] | 27% | 10% | 122.7 [89.1, 163.1] | 0.10 per episode |

**STOP: line_ahead contains 13% < 40% of medium fires (too hard)**

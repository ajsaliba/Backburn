# Controllability gate — 20261111-1006_eval_val_bucket_L1400_gate

Medium scenarios (n = 30, chosen with do-nothing only): val_bentael_01_05, val_bentael_01_26, val_bentael_01_00, val_bentael_01_14, val_akkar_01_05, val_bentael_01_33, val_chouf_01_02, val_bentael_01_02, val_bentael_01_29, val_bentael_01_06, val_bentael_01_25, val_bentael_01_07, val_bentael_01_04, val_bentael_01_15, val_bentael_01_20, val_bentael_01_16, val_bentael_01_28, val_bentael_01_38, val_akkar_01_04, val_bentael_01_22, val_chouf_01_05, val_chouf_01_09, val_bentael_01_12, val_akkar_01_08, val_bentael_01_36, val_bentael_01_23, val_akkar_01_02, val_chouf_01_03, val_bentael_01_03, val_bentael_01_19
Contained = not escaped and ≤ 1.0 ha growth in the last hour (or out).

| Policy | n | Contained | Escaped | Fires out | Burned ha | Crews caught |
|---|---|---|---|---|---|---|
| do_nothing | 30 | 0% [0%, 0%] | 27% | 0% | 168.6 [122.1, 222.2] | 0.00 per episode |
| nearest | 30 | 13% [3%, 27%] | 30% | 13% | 144.4 [93.8, 199.9] | 0.10 per episode |
| line_ahead | 30 | 17% [3%, 30%] | 23% | 13% | 143.3 [95.8, 193.4] | 0.17 per episode |

**STOP: line_ahead contains 17% < 40% of medium fires (too hard)**

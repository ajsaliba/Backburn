# VERDICT — the judge

> The examiner: the same exam for every candidate, graded the same way, with honest error bars.

## In one sentence
VERDICT runs every strategy (the rule baselines and the learned commander) on the same fixed set of fires and reports
who did better, with confidence intervals, so a lucky run cannot pass for a real improvement.

## What it does
- Keeps two frozen sets of 60 fires each: a **validation** set for checking progress, and a **test** set used only
  once, for the final report.
- Refuses to run the test set unless explicitly asked for the final report.
- Plays every strategy on exactly the same fires, so differences come from the strategies, not from the dice.
- Computes averages with 95 % confidence intervals and paired comparisons ("B beats A on how many fires?").
- Runs realism checks on the simulator itself (does fire lean with the wind and the slope?) and a single pass/fail
  acceptance table.

## Who it talks to
```mermaid
flowchart LR
  VERDICT(("VERDICT")) -->|"exam fires"| ARENA
  DOCTRINE -->|"strategies"| VERDICT
  COMMANDER -->|"trained model"| VERDICT
  VERDICT -->|"results, plots"| LOGBOOK
```

## Why it matters
The project claims the commander works on maps, fires and winds it never trained on. VERDICT is what makes that claim
checkable, and keeps the team from tuning on the final exam by accident.

## A day in its life
A teammate evaluates "nearest" and "line ahead" on the validation set. VERDICT plays both on the same 60 fires,
writes one row per fire, and reports for example that line ahead contained 17 % of the medium fires, with its interval.

## Words you may hear
| Word | Meaning |
|---|---|
| Validation set | Fires used to check progress during development |
| Test set | Fires used once, at the end; frozen and protected |
| Confidence interval | The range the true average most likely lies in |
| Bootstrap | Re-sampling the results many times to get that range |
| Paired comparison | Comparing two strategies fire by fire |

## Limits
60 fires per set gives intervals of a few percent; small differences between strategies may not be significant.

For engineers: [TECHNICAL.md](TECHNICAL.md).

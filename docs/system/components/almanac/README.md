# ALMANAC — the book of numbers

> The project's reference book: every speed, size and threshold the simulator uses, written in one place.

## In one sentence
ALMANAC is the set of settings files that hold every number of the simulation (how fast a truck drives, how much
water a helicopter carries, what a village is worth), plus the small loader that reads them and stamps them with a
fingerprint.

## What it does
- Keeps every assumed number out of the program code, in plain text files a person can read and argue about.
- Marks each uncertain number with a colour flag (🔴 guess, 🟡 sourced but approximate) and links to its source.
- Lets an experiment change a number for one run without editing the files ("make the wind 20 % stronger").
- Computes a short fingerprint of all the numbers, written into every result, so two results can only be compared
  when they used the same settings.

## Who it talks to
```mermaid
flowchart LR
  ALMANAC(("ALMANAC<br/>settings"))
  ALMANAC -->|fire numbers| EMBER
  ALMANAC -->|unit speeds, tanks, rules| VANGUARD
  ALMANAC -->|road and walking speeds| WAYFINDER
  ALMANAC -->|window size, weather, reward| ARENA
  ALMANAC -->|fingerprint + copy of settings| LOGBOOK
```

## Why it matters
The instructor will ask "where does this 700 litres come from?". With ALMANAC the answer is always in one file, with
a source and a confidence flag. And because results carry the settings' fingerprint, nobody can accidentally compare a
run on old physics with a run on new physics.

## A day in its life
A teammate wants to know whether stronger winds make the learner fail. They start an evaluation with
`scenario.wind.speed_scale=1.2`. ALMANAC reads the files, applies that one change on top, computes a new fingerprint
and every worker process receives exactly the same settings.

## Words you may hear
| Word | Meaning |
|---|---|
| Config | One settings file (fire, units, scenario, reward, tiles) |
| Override | A change applied for one run only |
| Config hash | The fingerprint of all settings (12 hex characters) |
| sim_version | A version number raised whenever physics or settings change |
| 🔴 / 🟡 | Confidence flag of an assumed number |

## Limits
The numbers are only as good as their sources; many 🔴 values are reasoned guesses that the team chose to accept.

For engineers: [TECHNICAL.md](TECHNICAL.md).

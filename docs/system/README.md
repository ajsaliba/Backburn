# The system in plain words

> For anyone: a visitor, a reviewer, a new contributor, family. Engineers: [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md).
> The whole process from start to finish, stage by stage: [END_TO_END.md](END_TO_END.md).

## What we built
A computer program that learns to command wildfire fighters. It practises on thousands of simulated fires on real
Lebanese terrain, deciding every 5 simulated minutes where each helicopter, fire engine, hand crew and drone should
go. Then it is tested on places and weather it has never seen, against sensible hand-written rules.

The system is made of 18 parts. Each has a short name that says what it is, like the crew of a ship.

## The parts, grouped by job

```mermaid
flowchart LR
  subgraph PREP["Prepare the world"]
    ATLAS["ATLAS<br/>maps of Lebanon"]
    ALMANAC["ALMANAC<br/>all the numbers"]
    PACT["PACT<br/>the shared agreement"]
  end
  subgraph SIM["Simulate a fire"]
    ARENA["ARENA<br/>the training ground"]
    EMBER["EMBER<br/>fire physics"]
    VANGUARD["VANGUARD<br/>the responders"]
    WAYFINDER["WAYFINDER<br/>the satnav"]
    AFTERBURNER["AFTERBURNER<br/>the turbo"]
    CHRONICLE["CHRONICLE<br/>the recorder"]
  end
  subgraph LEARN["Learn and judge"]
    COMMANDER["COMMANDER<br/>the learner"]
    DOCTRINE["DOCTRINE<br/>the rule book"]
    VERDICT["VERDICT<br/>the judge"]
    LOGBOOK["LOGBOOK<br/>the lab notebook"]
  end
  subgraph SHOW["Show it"]
    PANORAMA["PANORAMA<br/>3D viewer"]
    BEACON["BEACON<br/>live broadcast"]
    SHOWCASE["SHOWCASE<br/>the website"]
    HANGAR["HANGAR<br/>build, test, ship"]
  end
  subgraph WATCH["Watch the training PCs (FLEETWATCH)"]
    SENTRY["SENTRY<br/>reporter on each training PC"]
    WATCHTOWER["WATCHTOWER<br/>hub on each admin PC"]
    LOOKOUT["LOOKOUT<br/>the admins' page"]
    SIGNAL["SIGNAL<br/>the secret handshake"]
  end
  PREP --> SIM --> LEARN
  SIM --> SHOW
  LEARN --> WATCH
```

| Part | In one line | Read more |
|---|---|---|
| ATLAS | Turns satellite data of Lebanon into maps the fire can burn on | [ATLAS](components/atlas/README.md) |
| ALMANAC | Keeps every number (speeds, volumes, values) in one place, with its source | [ALMANAC](components/almanac/README.md) |
| PACT | The agreement every part follows about what data looks like | [PACT](components/pact/README.md) |
| EMBER | Decides where the fire goes, minute by minute, from fire science | [EMBER](components/ember/README.md) |
| AFTERBURNER | Makes the busiest calculations faster, and keeps parallel runs lean, without changing any result | [AFTERBURNER](components/afterburner/README.md) |
| VANGUARD | The helicopters, engines, hand crews and drones, each with its routine | [VANGUARD](components/vanguard/README.md) |
| WAYFINDER | Finds the quickest safe way by road, off-road or on foot | [WAYFINDER](components/wayfinder/README.md) |
| ARENA | The practice world: sets up a fire, takes orders, scores the outcome | [ARENA](components/arena/README.md) |
| CHRONICLE | Records every minute so it can be replayed | [CHRONICLE](components/chronicle/README.md) |
| COMMANDER | The learner: copies a rule first, then learns by trial and error to give better orders (D207) | [COMMANDER](components/commander/README.md) |
| DOCTRINE | Hand-written strategies the learner must beat | [DOCTRINE](components/doctrine/README.md) |
| VERDICT | Runs the exams and reports results with error bars | [VERDICT](components/verdict/README.md) |
| LOGBOOK | Gives every experiment a folder with everything needed to repeat it | [LOGBOOK](components/logbook/README.md) |
| BEACON | Streams a running simulation live to the browser | [BEACON](components/beacon/README.md) |
| PANORAMA | Shows a fire as a 3D landscape you can fly over | [PANORAMA](components/panorama/README.md) |
| SHOWCASE | The public website of the project | [SHOWCASE](components/showcase/README.md) |
| HANGAR | Automatic checks, packaging and releases | [HANGAR](components/hangar/README.md) |
| SENTRY | Runs the training on a training PC, reports how far it is, pauses or stops it when an admin asks (D228) | [SENTRY](components/sentry/README.md) |
| WATCHTOWER | The hub on an admin PC that every training PC reports to, by IP address | [WATCHTOWER](components/watchtower/README.md) |
| LOOKOUT | The admins' console: the fleet, the selected PC's 72-hour budget, pause / resume / stop | [LOOKOUT](components/lookout/README.md) |
| SIGNAL | How a training PC and an admin PC prove they belong together and sign every message | [SIGNAL](components/signal/README.md) |

## How one practice decision happens (once the COMMANDER exists)
1. **ARENA** hands the **COMMANDER** a picture of each running fire.
2. The **COMMANDER** answers with an order for each unit: a place and a task.
3. In **ARENA**, the **VANGUARD** units carry the orders out for 5 simulated minutes, asking **WAYFINDER** for routes,
   while **EMBER** moves the fire.
4. **ARENA** scores what happened (villages and forest lost, crews in danger, flight time) and sends the new picture
   back.
5. After a few thousand such decisions, the **COMMANDER** studies the results and adjusts itself.

## What this design pass improved
- **Fewer repeated route searches.** Crews kept asking for the same route into the fire every minute. **WAYFINDER** now
  remembers its answers. Same results, to the last digit; 6–9 % faster per decision on average, about twice as fast
  when crews keep re-planning around a running front.
- **Fewer idle cores during training (measured, then removed).** Letting each worker run several practice fires in turn
  gave about +22 % decisions per second in a model built on measured times. That training code was removed on
  2026-11-12 with the rest (below); the measurements are kept for whoever writes the new one.
- **Less memory per practice fire.** Practice fires in the same worker now share the loaded maps (~100 MB per extra fire
  instead of ~310 MB).
- **Names and documents for every part**, each with a plain-language page and an engineering page with diagrams.
- **Parts that can be swapped without touching the rest (2026-11-12).** A new kind of unit is one file plus one line
  in a list; a new rule policy or a trained model is found by its name; the practice ground no longer checks which
  kind of unit it is talking to, it asks the unit. A test now fails if one part starts using another part it should
  not know about. The simulator's results did not change by a single digit. How to extend it:
  [EXTENDING.md](EXTENDING.md).
- **A clean place for training (2026-11-12, D168).** All earlier training code was removed so the training part can be
  designed from scratch. Its place in the system (COMMANDER) is kept, with the list of parts it may use, and a test
  makes sure it stays empty until the real code arrives and then follows the rules.
- **The learner arrives (2026-11-17, D207).** COMMANDER now holds the training code: it copies the "nearest flames"
  rule first, then practises from calm to hard fire days with PPO, scored on the same outcomes the judge reports.

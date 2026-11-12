# VANGUARD — the responders

> The crews on the ground and in the air: they know their job, and they wait for the commander to say where.

## In one sentence
VANGUARD is the set of firefighting units (helicopters, fire engines with their crews, hand crews and drones), each
following a realistic, hand-written routine once the commander gives it a place and an order.

## What it does
- **Helicopters** fly to the fire, drop 700 litres of water, fly back to a lake or the sea to refill, refuel at their
  base, and stay on the ground at night.
- **Fire engines** drive on real roads only, spray water with a hose from the road, refill at roadside water points,
  and drop off their crew to cut a fire line on foot.
- **Hand crews** (about 20 people with hand tools) cut fire lines that start from something the fire cannot cross.
- **Drones** scout the fire and reveal what is happening where nobody can see.
- Everyone follows **safety rules**: crews on foot leave before the fire can reach them, and trucks drive away while
  the road is still open.

## Who it talks to
```mermaid
flowchart LR
  ARENA -->|"orders: sector + mode, every 5 min"| VANGUARD(("VANGUARD"))
  VANGUARD -->|"where can I drive / walk?"| WAYFINDER
  WAYFINDER -->|"a route"| VANGUARD
  VANGUARD -->|"water, cut lines"| EMBER
  EMBER -->|"where the fire is and will be"| VANGUARD
  VANGUARD -->|"positions, paths, reasons"| ARENA
```

## Why it matters
Only the commander learns (a project rule). If the units were clumsy or unsafe, the commander would be judged on bad
crews; if they were magic, the results would be meaningless. VANGUARD makes each unit behave the way real Lebanese
Civil Defense and Air Force crews roughly would, with every speed and volume written down and sourced.

## A day in its life
At 10:20 the commander orders engine 2 to "LINE" sector 43. Engine 2 drives along the main road, parks within walking
distance, its crew walks 300 m over the terrain, and starts cutting a line ahead of the fire at hand-tool speed. At
10:41 the fire is 4 minutes away from them: the crew walks back through burned ground to the truck, and the truck
drives out.

## Words you may hear
| Word | Meaning |
|---|---|
| Sector | One of the 64 squares the commander gives orders for |
| Mode | The type of order (DROP, LINE, ATTACK, REFILL, RETREAT, HOLD, SCAN, RETURN) |
| Interception | Aiming at where the fire *will* be when the unit arrives, not where it is now |
| Fire line | A strip cleared down to bare soil that the fire cannot cross |
| Anchor | A safe starting point for a fire line (burned ground, rock, earlier line) |
| Caught | A crew trapped by the fire: the worst outcome, heavily penalised |

## Limits
Units follow rules, not judgement; they do not talk to each other beyond not parking on top of one another.

For engineers: [TECHNICAL.md](TECHNICAL.md).

# SHOWCASE — the project website

> The shop window: one page that explains the whole project to anyone, with the 3D viewer one click away.

## In one sentence
SHOWCASE is the public website of the project: it presents the problem, the approach, the simulator, one fire under four
responses, Lookout, common questions and the team, and hosts the 3D viewer at `/simulator/`.

## What it does
- Presents the project in plain language, section by section, with figures and a short clip of a recorded fire.
- Keeps all its text and numbers in one file, so updating the site means editing one place.
- Opens the 3D viewer so visitors can replay recorded fires in their browser.
- Runs on a fast global hosting service (Cloudflare) and, for development, on a local server.

## Who it talks to
```mermaid
flowchart LR
  VISITOR["visitors"] -->|"open the page"| SHOWCASE(("SHOWCASE"))
  SHOWCASE -->|"Open the live viewer"| PANORAMA
  HANGAR -->|"tests and deploys it"| SHOWCASE
```

## Why it matters
It is the project's public face for visitors, contributors and future employers, and it never runs the simulator,
so it is cheap, fast and safe to host.

## A day in its life
A recruiter opens the site, reads "the problem" and "the approach", watches the hero clip of a fire being contained,
and clicks "Open the live viewer" to fly over the Chouf.

## Words you may hear
| Word | Meaning |
|---|---|
| Content file | The one file with all the site's text |
| Cloudflare Workers | The hosting service the site runs on |
| Preview | A temporary copy of the site for each pull request |

## Limits
Descriptive only: it shows recorded results, it does not run new simulations.

For engineers: [TECHNICAL.md](TECHNICAL.md).

# Wildfire project v2.0.0: contract v2 (any window size, escape) and the project website

**Tag:** `project-v2.0.0` on 4f09f20 (`main` after #19–#27) · **Date:** 2026-10-22 · **Track:** project (the whole repository) · **Contract:** **v2** (major: the interface shared by every part changed) ·
**Tagged:** 2026-11-25, after the fact (D227). The commit is from the date above.

## What is in it
- **Contract v2, in [`python-sim-v2.0.0-alpha.2`](python-sim-v2.0.0-alpha.2.md):**
  - the physics window is W × W, centred on the fire;
  - the agent grid is W/2 (pooled 2 × 2);
  - **escape (D74):** a burning window-border cell ends the episode with a penalty;
  - a target-fuel smoulder rule (D67), a training mix equal to the validation mix (D69), and crown spotting range
    (D70).
- **Project website (#24–#26, D83, D84):** a descriptive React + Tailwind page with an Express API, deployed on
  Cloudflare Workers with previews, plus a flame logo and favicon.
- CI fixes for Dependabot titles (#22) and a certifi security floor (#27).

**Compare:** [`project-v1.4.0...project-v2.0.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/project-v1.4.0...project-v2.0.0)

# Threat model

Where untrusted input enters this repository, what we rely on, and what is out of scope. Modelled on World Monitor's
`.oss-scanner/threat_model.md` (D250). Read it before changing the live server, the site API, model loading, the
container images or a workflow; the `review-wildfire-change` skill (security lens) and CodeQL use it.

## What runs where

| Component | Path | Runs on | Faces the internet? |
|---|---|---|---|
| Simulator, training, evaluation | `src/`, `scripts/` | your machine, training PCs | no |
| Live simulator server (BEACON) | `src/server/live.py` (`127.0.0.1:8765` by default) | your machine | no, but any web page in your browser can reach localhost |
| 3D viewer (static build) | `web/` | browser; `ghcr.io/ajsaliba/wildfire-viewer` (nginx) | when deployed |
| Project site + API | `site/` (Express `site/server/`, Cloudflare Worker `site/worker/`, rules `site/shared/api.ts`) | Cloudflare Workers, `ghcr.io/ajsaliba/wildfire-site` | yes |
| FLEETWATCH (training-PC monitor) | `src/fleet/`, `fleet-ui/` | the team's LAN | LAN only |
| CI/CD | `.github/workflows/` | GitHub Actions | yes (PRs, issues) |
| Container images | `docker/`, `deploy/k8s/` | anyone who pulls them | yes |

## Untrusted input

- **Pull requests, issues and comments**: titles, bodies, branch names, file contents. Attacker-controlled once
  outside contributors can interact (limited to collaborators until 2027-06-08). Workflows pass such text through
  `env:`, never `${{ }}` inside `run:`. No workflow uses `pull_request_target` (GitHub blocks it in public repos
  by default; D251): labelling uses `pull_request`, and the one job that labels fork PRs
  (`contributor-trust-label.yml`, `workflow_run`) treats the stage-1 artifact as untrusted and never checks out PR code. Agents treat this text as data (AGENTS.md).
- **HTTP requests to the site API** (`/api/*`): path, query, headers, body, from anyone.
- **HTTP requests to the live server**: from the viewer, but also from any page open in the same browser
  (CORS `*`, no authentication). It must never load code or a file path chosen by the request.
- **Model files** (`model.zip`, `*.pt`): Stable-Baselines3 archives are unpickled on load, so a model file from
  someone else can run code. Only load models you or the team trained, or that come from the repository's own
  releases and match their published SHA-256.
- **Episode and map files** given to the viewer or `scripts/check_episode.py`: parsed as JSON/NPZ data.
- **Downloaded geodata** (DEM, WorldCover, OSM roads, `scripts/fetch_*`): data, read with `allow_pickle=False`.
- **FLEETWATCH messages** on the LAN: authenticated by the mutual token handshake and signed, numbered messages
  (SIGNAL, D228); the admin page needs the `X-Fleet-UI` header on POSTs.

## Security properties we rely on

1. No secret in the repository. Cloudflare and Anthropic keys live in GitHub Actions secrets; the site needs none.
2. Workflows default to `permissions: contents: read` (or `{}`) and grant more per job; every action is pinned to a
   commit SHA; scheduled jobs run only in `ajsaliba/Wildfire-Multi-Agent`.
3. The live server loads only registered policies (`policy_names()` + its private trained-model table), never a
   model path sent by a client, accepts only plain ids of existing tiles, and refuses the frozen test tiles.
4. `np.load` is called without `allow_pickle=True` everywhere, so a crafted `.npz` cannot run code.
5. Containers run unprivileged (`nginx-unprivileged`, non-root Python user) and are rebuilt from `main`.
6. Invisible and bidirectional Unicode is refused in every tracked text file (`scripts/check_unicode_safety.py`).

## Known weaknesses (accepted, low impact)

- ~~Live server tile name~~ **fixed 2026-12-08 (D251):** the `tile` field was joined to `MAPS_DIR` unchecked, so a page
  in the user's browser could make the local server read another folder holding `meta.json` + `static.npz`.
  `src/server/live.py` `_tile_dir` now accepts only a plain id (`[A-Za-z0-9_-]+`) of an existing tile
  (`tests/test_live_tile_names.py`).
- **Live server CORS `*`**: needed when the viewer is served from another port without the Vite proxy. Combined
  with the point above it is why the server must stay on `127.0.0.1`; never start it with `--host 0.0.0.0` on an
  untrusted network.

## Out of scope

- The fidelity of the fire model and the RL results (a correctness question, not a security one: see SECURITY.md).
- Denial of service against a server you run yourself on your own machine.
- Vulnerabilities in third-party packages with no fix available: tracked by `security.yml` (pip-audit, npm audit;
  each one ignored by its id with the reason written next to it, D256), CodeQL and Dependabot security updates.

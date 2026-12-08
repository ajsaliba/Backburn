# HANGAR — technical reference

`.github/workflows/` · `docker/` · `deploy/k8s/` · `compose.yaml` · `docs/releases/` · owner **both** · decisions D58
(CI), D65 (versions), D79 (integration), D113/D115/D118 (containers), D169 (architecture guard), D173 (sample-episode checks), D193 + D203 + D204 (viewer truth check
in CI) · checked against `feat/viewer-v1-v6b` on 2026-11-17. Deep dives: [`docs/how-ci-works.md`](../../../how-ci-works.md), [`docs/how-containers-work.md`](../../../how-containers-work.md).

## Responsibilities
**Does:** CI (lint, contract sync, pytest), the architecture guard (one check per component + whole system, D169),
simulator↔viewer integration, PR team rules and PR format, labels, weekly
health, security audits, workflow lint, site CI + Cloudflare deploys, container builds (kind test, GHCR publish),
release notes.
**Does not:** train or benchmark at scale (2-vCPU runners).

## Code map
| File | Role |
|---|---|
| `ci.yml` | `uv sync --locked` → ruff → `check_contract_sync.py` → pytest |
| `integration.yml` | record an episode → `check_episode.py` → viewer build → headless browser |
| `pr-checks.yml` (`scripts/ci_pr_checks.py`) | frozen sets unchanged since `test-set-v1`; contract change needs PROJECT.md; run folders complete; architecture change needs a §16 decision + the human label `architecture-change` |
| `architecture.yml` (`scripts/check_architecture.py`, `scripts/check_component_docs.py`) | matrix of `Architecture / <component>` jobs from `components.yaml` + `Architecture / whole system`: dependency rule, the lock `docs/system/architecture.lock.json` (interfaces, communication, registry, private imports), component docs |
| `pr-format.yml` (`scripts/ci_pr_format.py`) | title `type(scope): summary` ≤ 72; What / Why / How tested |
| `weekly.yml` · `security.yml` · `workflow-lint.yml` · `label.yml` | health benchmark + baselines on val · pip-audit / npm audit · actionlint · area labels |
| `lint.yml` · `viewer-truth.yml` · `codeql.yml` · `ci-health.yml` · `contributor-trust.yml` · `claude-review.yml` (D250, `.github/scripts/`) | unicode safety + Markdown ratchet · viewer truth check (PRs: label `truth-check`) · CodeQL daily · weekly rolling `ci-health` issues · `trust:*` label on outside PRs · opt-in AI review (label `claude-review`); conventions: SHA-pinned actions, least privilege, concurrency, fork guards (`docs/how-ci-works.md`, `docs/how-tooling-works.md`) |
| `site.yml` · `deploy-site.yml` | SHOWCASE CI · Cloudflare preview / production |
| `containers.yml` + `docker/*.Dockerfile` + `deploy/k8s/` + `compose.yaml` | `wildfire-sim` / `wildfire-viewer` / `wildfire-site` images, kind test, GHCR |
| `release-notes.yml` + `docs/releases/` | GitHub Releases per tag notes file, three live tracks (`project-v*`, `python-sim-v*`, `web-viewer-v*`), `UNRELEASED.md` (skipped), `retired/` (not published); append-only history (D227, `/release-notes`, `/project-history`) |
| `deploy/training/` (D211) | training package: `package.ps1` → `dist/*.zip` (git file list ∩ training paths, `BUILD_INFO.json` commit + dirty + manifest SHA-256, forward-slash zip entries); `install` / `train` / `collect` (`.ps1` + `.cmd` launchers, `.sh` for Linux), `tensorboard.cmd`, `build_docs.py` (the guides in `docs/training-run/` → PDF via headless Edge/Chrome), `README.md`. Not in `components.yaml` paths yet (registry change = team decision); non-Python, so no check depends on it |

## Interfaces
GitHub events (PR, push, tag, schedule, manual); images `ghcr.io/ajsaliba/wildfire-{sim,viewer,site}`; release tags
`python-sim-v*`, `web-viewer-v*`.

## Diagrams
```mermaid
flowchart LR
  PR["pull request into main"] --> CI["ci.yml<br/>ruff · contract · pytest"]
  PR --> RULES["pr-checks.yml<br/>team rules"]
  PR --> ARCH["architecture.yml<br/>1 check per component + whole system"]
  ARCH --> MERGE
  PR --> FMT["pr-format.yml"]
  PR --> INT["integration.yml<br/>episode → check → viewer → browser"]
  PR --> CONT["containers.yml<br/>build · kind test"]
  CI --> MERGE{"all green?"}
  RULES --> MERGE
  FMT --> MERGE
  INT --> MERGE
  CONT --> MERGE
  MERGE -->|"merge commit"| MAIN["main"]
  MAIN --> PUB["containers.yml publish → GHCR"]
  MAIN --> REL["release-notes.yml (tags)"]
```
What a pull request goes through (path filters decide which workflows run).

```mermaid
flowchart TB
  subgraph K8S["Kubernetes (deploy/k8s base + overlays/local)"]
    JOB["Job: wildfire-sim<br/>(records an episode, ends)"]
    V["Deployment: wildfire-viewer<br/>nginx :8080"]
    S["Deployment: wildfire-site<br/>Express :8080 (+ /simulator/)"]
  end
  GHCR["ghcr.io/ajsaliba/wildfire-*"] --> JOB
  GHCR --> V
  GHCR --> S
```
Deployment view of the three images: the simulator is a batch job, viewer and site are services.

## Data and state
Workflow artifacts; images in GHCR; releases on GitHub.

## Performance
Runners: 2 vCPU (D115 CPU requests). Heavy runs stay on the laptops.

## Configuration
Workflow YAML, Dependabot (actions + base images monthly), repository secrets.

## Tests
`tests/test_ci_pr_checks.py`, `tests/test_ci_pr_format.py`, `tests/test_hooks.py`, `tests/test_architecture.py`,
`tests/test_architecture_lock.py`; `workflow-lint.yml`.

## Change recipe
New workflow → `docs/how-ci-works.md` table + README `.github/` row; image change → `docs/how-containers-work.md` +
`/containers` skill. A new component appears as a new `Architecture / <id>` check by itself (the matrix reads
`components.yaml`); add it to the required checks. Changing the architecture checker's rules is itself an architecture
decision (§16 row).

## Known limits and next steps
Containers exclude the training stack (PyTorch CUDA) on purpose; training runs natively on Windows/Linux PCs from the
training package (`deploy/training/`, D211): GPU passthrough to containers on Windows needs Docker Desktop + WSL 2 +
the NVIDIA container toolkit, far more setup than uv on a bare PC. Tested 2026-11-20 by installing the package into an
empty folder (uv from cache): tests 57 passed, smoke run OK, commit recorded from `BUILD_INFO.json`.

GitHub runners have no GPU: headless Chromium uses SwiftShader (software WebGL), which draws the full V6 viewer scene at
~0.1–0.2 frames/s (measured 2026-11-17 on a runner and with SwiftShader on the RTX 4050 laptop). So the `viewer` job of
`integration.yml` checks playback with the frame-step keys, which do not wait for drawn frames (D204), and
`viewer-truth.yml` (D250: its own workflow, on PRs only with the label `truth-check`, one parallel job per episode) switches the decorative layers off and checks a sample (3 episodes × 5 frames); the full truth check (every episode × 20 frames) runs on a GPU. `ci.yml` step "Sample
episodes" replay-checks every committed demo episode file (`check_episode.py --all --true-north`, D173).

---
name: containers
description: Work on the container images and their deployment — docker/*.Dockerfile (sim, viewer, site), .dockerignore, compose.yaml, the Kubernetes files in deploy/k8s (kustomize base + local overlay), and .github/workflows/containers.yml that builds the images, tests them in a kind cluster and publishes them to GitHub Packages (ghcr.io/ajsaliba/backburn-*). Use when an image fails to build, a new dependency/file/script must reach an image, a Kubernetes object or probe changes, packages must be published or pinned, or someone asks how to run the project with Docker or Kubernetes.
---

# Containers (D113)

Read `docs/how-containers-work.md` first (what each image holds, why, how publishing works). CI table:
`docs/how-ci-works.md`. The images package the **current** code; they never change physics, configs or results.

## Map
| File | Change it when |
|---|---|
| `docker/sim.Dockerfile` | a new top-level folder the simulator reads at run time (today: `src/ configs/ data/ scripts/ web/public/data`), a new extra, a new env var. Python version follows `.python-version`; uv pin follows `uv --version` |
| `docker/viewer.Dockerfile` · `docker/viewer-nginx.conf` | the viewer's build command or headers change. Headers = `site/shared/api.ts` `SECURITY_HEADERS` (change both; nginx repeats them in `/assets/`) |
| `docker/site.Dockerfile` | `site/package.json` build/start scripts change, or the site needs a new runtime file |
| `.dockerignore` | a big or private folder appears at the root (it must not reach the builder) |
| `deploy/k8s/base/*.yaml` | ports, probes, replicas, resources (🟡), security settings; image tags in `kustomization.yaml` |
| `deploy/k8s/overlays/local/` | only image name mapping for self-built `:local` images |
| `.github/workflows/containers.yml` | triggers (`paths` must list every folder an image copies), tags, the kind smoke checks |

## Rules
- Images run as a **numeric non-root user** (sim 10001, site 1000, viewer 101); the namespace enforces Pod Security
  `restricted`, so a pod without `runAsNonRoot`, `seccompProfile: RuntimeDefault`, `allowPrivilegeEscalation: false`
  and `capabilities.drop: [ALL]` is refused.
- Lockfile first, then code (layer cache). Keep `uv sync --locked` / `npm ci`: an image must have the tested versions.
- No PyTorch / GPU in the sim image unless the team decides it (multi-GB; training runs on the laptops).
- Keep `imagePullPolicy: IfNotPresent` (kind loads images; `:latest` would otherwise force a pull).
- Never put a token in a file. Pulling private packages = secret `ghcr-pull` created by hand (guide), pushing = the
  workflow's own `GITHUB_TOKEN` (`packages: write` only in the publish job).
- Publishing happens only after the kind test, from `main`, `chore/containers*` branches and version tags; never from PRs.
- New behaviour or number → `proposed` row in `PROJECT.md` §16 + `docs/knowledge/implementation-decisions.md` (rule 7).

## Check locally (Docker Desktop running; the network here can be very slow, run builds in the background)
```sh
docker build -f docker/sim.Dockerfile -t backburn-sim:local .        # same for viewer, site
docker run --rm backburn-sim:local                                   # records + checks chouf_01 nearest s3
docker run --rm -p 8080:8080 backburn-site:local                     # curl localhost:8080/api/health
docker compose up --build
kubectl kustomize deploy/k8s/overlays/local                          # render only, no cluster needed
kubectl apply -k deploy/k8s/overlays/local                           # Docker Desktop Kubernetes or kind
```
`gh` is not logged in on Antonios's laptop: you can't read Actions logs or package pages; the user checks
github.com → Actions → Containers, and the repository's **Packages**. Reproduce a failing job locally with the
commands above.

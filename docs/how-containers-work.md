# How the containers work (Docker, Kubernetes, GitHub Packages)

Decision D113 (`PROJECT.md` §16, detail in `docs/knowledge/implementation-decisions.md`). Files: `docker/`,
`.dockerignore`, `compose.yaml`, `deploy/k8s/`, `.github/workflows/containers.yml`.

## Why containers

Today, running the project needs `uv`, Python 3.11, Node 22, two `npm ci` installs and the right commands in the right
folder. A **container image** packs one program with everything it needs (operating-system libraries, Python or Node,
the exact locked packages, our code and data) into one file that runs the same on any machine with Docker: a
laptop, a GitHub runner, or a **Kubernetes** cluster, which runs and restarts many containers for us. The images are
published as **GitHub Packages** of this repository, so anyone with access can run the current version with one command
and no setup.

Containers do **not** change any result: the images run the same code, configs and data as a checkout.

## The three images

| Image (GitHub Package) | Dockerfile | What runs inside | Size (local build) |
|---|---|---|---|
| `ghcr.io/ajsaliba/backburn-sim` | `docker/sim.Dockerfile` | the Python simulator: `src/`, `configs/`, the 65 tiles + road caches (`data/`), `scripts/`; core packages + Numba (`--extra speed`). Default command: record one episode on `chouf_01` (nearest-flames, seed 3) and check it with `scripts/check_episode.py` | see `docker image ls` |
| `ghcr.io/ajsaliba/backburn-viewer` | `docker/viewer.Dockerfile` | the web viewer's production build (`web/`, with the recorded demo episodes) served by nginx on port 8080 | |
| `ghcr.io/ajsaliba/backburn-site` | `docker/site.Dockerfile` | the project website's Express server (`site/`) on port 8080, with the viewer at `/simulator/` (D97) | |

Why three and not one: they are three different programs with different runtimes (Python, nginx, Node) and different
lives (the simulator is a **batch job** that ends; the viewer and site are **services** that keep answering). The viewer
and the site match our release tracks (`docs/releases/`): `python-sim-v*` → `backburn-sim`, `web-viewer-v*` →
`backburn-viewer` and `backburn-site` (the site ships that viewer). Until 2026-12-22 the same images were published
as `ghcr.io/ajsaliba/wildfire-{sim,viewer,site}` (D258); those keep their old versions but get no new ones.

**Not in the images:** PyTorch and the training stack (`--extra rl`: a multi-GB CUDA download, and training runs on our
laptops' GPUs), rasterio (`--extra gis`, only for rebuilding tiles), the tests, the docs.

### How a Dockerfile is built (the ideas you need)

Each Dockerfile has **two stages**. The first (`build`) has the tools: `uv` or `npm`, compilers, dev dependencies.
The second (`runtime`) starts again from a small base image and copies **only the result** (`/opt/venv`, `dist/`,
`build/`). So the published image has no package manager, no download cache and no build tools: smaller, and less
for an attacker to use.

Each instruction is a **layer**, cached by Docker. We copy the lockfiles (`uv.lock`, `package-lock.json`) **before**
the code and install packages first: changing a `.py` or `.tsx` file then reuses the slow install layer and only redoes
the last, fast steps. `.dockerignore` keeps `node_modules`, `.git`, docs etc. out of the build entirely, and env files (`.env`, `.env.*`, `.dev.vars`) too, so no secret can end up in an image layer (D118).

All three run as a **non-root user with a fixed number** (sim 10001, site 1000 = `node`, viewer 101 = `nginx`), so a
bug in our code can't change the container's system files, and Kubernetes can check it (`runAsNonRoot`).

The same lock rules as CI: `uv sync --locked` and `npm ci` fail if a lockfile is out of date, so an image always has
exactly the versions we tested.

## Run them with Docker

From the repository root (Docker Desktop running):

```sh
# Use the published packages (public since 2026-12-08: no login needed)
docker run --rm ghcr.io/ajsaliba/backburn-sim:latest
docker run --rm -p 8080:8080 ghcr.io/ajsaliba/backburn-site:latest      # http://localhost:8080
docker run --rm -p 8081:8080 ghcr.io/ajsaliba/backburn-viewer:latest    # http://localhost:8081

# Or build from your checkout
docker build -f docker/sim.Dockerfile -t backburn-sim:local .

# Any other simulator script: put the command after the image name
docker run --rm ghcr.io/ajsaliba/backburn-sim:latest python scripts/benchmark.py --workers 2 --scenarios 4
docker run --rm -e WILDFIRE_NUMBA=0 ghcr.io/ajsaliba/backburn-sim:latest   # NumPy path (identical results)
```

**Docker Compose** (`compose.yaml`) starts site + viewer together, and the simulator on request:

```sh
docker compose up --build              # site on :8080, viewer on :8081 (Ctrl+C stops both)
docker compose run --rm --build sim    # the simulator's default command; episodes go to the volume "episodes"
```

## Run them on Kubernetes

Kubernetes runs containers on a cluster of machines and keeps them in the state we describe in YAML files
(`deploy/k8s/`). The pieces we use:

| Object | File | Why |
|---|---|---|
| **Namespace** `backburn` | `base/namespace.yaml` | our own space in the cluster. Label `pod-security…: restricted`: the cluster **refuses** any of our pods that runs as root, keeps Linux capabilities or can gain privileges |
| **Deployment** `site` (2 replicas) | `base/site.yaml` | keeps 2 copies of the website running; replaces a crashed one; a new version is rolled out one pod at a time, so the site never goes down |
| **Deployment** `viewer` (1 replica) | `base/viewer.yaml` | same for the viewer |
| **Service** `site`, `viewer` | same files | one fixed name and port (80) in front of the pods, whichever pods are alive |
| **Job** `sim` | `base/sim-job.yaml` | runs the simulator **once to the end** (records + checks one episode); retried once if it fails, removed a day after it finished |

**Probes:** Kubernetes calls `GET /api/health` (site) and `GET /healthz` (viewer). *Readiness* = send traffic only to
pods that answer; *liveness* = restart a pod that stopped answering. **Resources:** each pod asks for some CPU/memory
(`requests`, used to place it) and may not use more memory than `limits` (🟡 rough numbers, raise them if pods are
`OOMKilled`). The simulator asks for only 500m CPU but has no CPU limit, so it still uses every free core: a
GitHub runner for a private repository has 2 vCPUs, and kind's own pods already reserve ~0.95 of them, so a 1-CPU
request could never be placed (the pod stayed `Pending` and CI timed out after 15 min, D115). **Read-only file system** for site and viewer (nginx gets a writable `/tmp`); the simulator Job writes
its episode, so its file system stays writable.

**Kustomize** (built into `kubectl`) puts the files together. `base/kustomization.yaml` lists them and says which image
version to use (`images: … newTag: latest`); `overlays/local/` reuses the whole base and only swaps the images for the
ones you built yourself (`backburn-*:local`).

```sh
kubectl kustomize deploy/k8s/base              # print what would be applied (no cluster needed)
kubectl apply -k deploy/k8s/base               # deploy the published packages
kubectl -n backburn get pods                   # site ×2, viewer ×1 Running; sim-… Completed
kubectl -n backburn logs job/sim               # the simulator's output
kubectl -n backburn port-forward service/site 8080:80     # then http://localhost:8080
kubectl delete -k deploy/k8s/base              # remove everything
```

To pin a version instead of `latest`, change `newTag` in `base/kustomization.yaml` (e.g. `sha-1a2b3c4`). A Job can't be
changed after it was created: `kubectl -n backburn delete job sim` before applying a new simulator version.

### A cluster on your laptop

- **Docker Desktop:** Settings → Kubernetes → Enable. It shares Docker's images, so after building the three
  `backburn-*:local` images: `kubectl apply -k deploy/k8s/overlays/local`.
- **kind** (Kubernetes in Docker, what CI uses): `kind create cluster --name backburn`, then
  `kind load docker-image --name backburn backburn-site:local backburn-viewer:local backburn-sim:local`, then the same
  `kubectl apply -k deploy/k8s/overlays/local`.

### The pull secret (only if the packages are made private again)

The repository and its three packages are public since 2026-12-08, so `docker` and a cluster pull them without logging
in. The steps below are only needed if the packages are ever made private again. Make a GitHub **personal access token
(classic)** with only `read:packages`, then:

```sh
docker login ghcr.io -u <github-user>                      # paste the token as password
kubectl create namespace backburn
kubectl -n backburn create secret docker-registry ghcr-pull \
  --docker-server=ghcr.io --docker-username=<github-user> --docker-password=<token>
```

Every pod lists `imagePullSecrets: ghcr-pull`. If the secret does not exist (public packages, or images loaded into a
local cluster) Kubernetes only logs a warning and pulls without it. Never commit a token.

## How the packages are published (`.github/workflows/containers.yml`)

```
build (sim, viewer, site in parallel)  →  kubernetes (kind cluster)  →  publish (not on PRs)
```

1. **build:** the GitHub Action `docker/build-push-action@v6` builds each image (layers cached in the GitHub Actions cache) and saves it as an
   artifact file. It adds the standard labels; `org.opencontainers.image.source` = this repository is what makes GitHub
   show the package on the repository page.
2. **kubernetes:** a fresh kind cluster, the three image files loaded into it, `kubectl apply -k
   deploy/k8s/overlays/local`. Passes only if site and viewer roll out, `/api/health`, `/`, `/simulator/`, `/healthz`
   and the viewer's episode list answer through the Services, and the simulator Job ends **Complete** (episode recorded
   and valid). On failure it prints `kubectl describe` and the pod logs.
3. **publish:** logs in to `ghcr.io` with the workflow's own token (`packages: write`, no personal token), loads **the
   same image files that passed step 2** (not a rebuild) and pushes them with these tags:

| Event | Tags |
|---|---|
| push to `main` | `latest`, `main`, `sha-<7 chars>` |
| push to a `chore/containers*` branch | the branch name (`chore-containers`), `sha-…` |
| tag `python-sim-v2.0.0` | `2.0.0` on `backburn-sim` (+ `sha-…` on all three) |
| tag `web-viewer-v1.2.0` | `1.2.0` on `backburn-viewer` and `backburn-site` (+ `sha-…` on all three) |
| pull request | nothing is published (build + kubernetes only) |

Where to see them: the repository page → **Packages** (right column), or `github.com/ajsaliba?tab=packages`.

**First publish, once:** if "publish" fails with `permission_denied`, open the package → Package settings →
*Manage Actions access* → add this repository with the **Write** role. To make a package public (only after the team
agrees): Package settings → *Change visibility*.

Dependabot (`.github/dependabot.yml`) opens one PR a month that bumps the base images (`python`, `node`,
`nginx-unprivileged`, `uv`); the workflow tests it in kind before anything is published.

## Limits (say them in the report)

- **No training in the images:** no PyTorch, no GPU. Training stays on the laptops (`uv sync --extra rl`).
- **One CPU type:** images are built for `linux/amd64` (GitHub runners, Windows/Intel laptops). On an ARM machine
  (Apple silicon) Docker emulates them, slowly.
- **Episodes stay in the container** unless a volume is mounted (`compose.yaml` mounts `episodes`); in Kubernetes,
  `kubectl logs job/sim` shows the result line, the file is lost with the pod. Copy it with
  `kubectl cp wildfire/<pod>:/app/web/public/data/runs ./runs` before the Job is cleaned up if you need it.
- **No Ingress / public URL:** the cluster files stop at Services (`port-forward` to reach them). The public website
  stays on Cloudflare Workers (`deploy-site.yml`, D84); this image is the same site for any Docker/Kubernetes host.
- **The simulator image is big** (the tile bank, Numba/LLVM, SciPy, matplotlib). Fine for this project; a slimmer
  image would drop matplotlib or Numba.

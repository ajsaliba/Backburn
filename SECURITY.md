# Security Policy

Backburn is an open-source project (GNU AGPL-3.0) by Antonios Saliba and Charbel Chaaya. Most of it runs on your own machine (the simulator, training, the viewer). The parts that face
the internet are the project website on Cloudflare Workers, the GitHub Actions workflows and the container images
published to GitHub Packages.

## Supported versions
| Version | Supported |
|---|---|
| `main` | ✅ |
| version tags (`python-sim-v*`, `web-viewer-v*`), `sim-v1` | ❌ frozen snapshots, not patched |
| container images `ghcr.io/ajsaliba/backburn-*:latest` / `:main` | ✅ rebuilt from `main` on every push |

Only the latest `main` is maintained and receives security fixes. A fix is never back-ported to an older tag: the
tags are frozen on purpose, so that results stay reproducible. Backburn is maintained as an open-source project by
its maintainers: security fixes land on `main` as soon as they can, on a best-effort basis (no paid support).

## Reporting a vulnerability
**Please do NOT report security vulnerabilities through public GitHub issues, pull requests or discussions.**

Report privately to the maintainers instead:
- **Email:** antonios.saliba1@gmail.com, with `SECURITY` in the subject line.
- **Directly:** contact either maintainer, Antonios Saliba or Charbel Chaaya.

The repository is public since 2026-12-08, and GitHub's private vulnerability reporting is on: the **preferred
channel** is the form under the **Security** tab → "Report a vulnerability"
(<https://github.com/ajsaliba/Backburn/security/advisories/new>). Email works too.

### What to include
- A description of the vulnerability and its possible impact
- Steps to reproduce it (commands, requests, files), and the commit or image tag you tested
- The affected component (website and its API, a workflow, a container image, the simulator, the viewer, a dependency)
- Any fix or mitigation you have found

### Response timeline
- **Acknowledgment:** within 3 days of your report
- **Initial assessment:** within 1 week
- **Fix:** depends on severity. A leaked secret is revoked immediately; a critical issue is fixed before other work.

### What to expect
- You receive an acknowledgment of your report.
- We work with you to understand and confirm the issue.
- We keep you informed of the progress toward a fix.
- You are credited in the fix commit, unless you prefer to stay anonymous.

## Security considerations
Where untrusted input enters and what the project relies on is written down in
[`docs/security/threat-model.md`](docs/security/threat-model.md). Automated checks: CodeQL (daily, `codeql.yml`),
pip-audit + npm audit (`security.yml`), Dependabot security updates, and the unicode safety check (`lint.yml`, the
pre-commit hook) (D250).

### Secrets
- The only secrets are the Cloudflare API token and account id that deploy the website (used only by
  `.github/workflows/deploy-site.yml`) and, optionally, the Anthropic API key of the opt-in AI review
  (`.github/workflows/claude-review.yml`, D250). They live in the repository's GitHub Actions secrets.
- Nothing in the repository needs an API key to run, test or build locally.
- **No secret is ever committed.** Local env files (`.env`, `.env.*`, Cloudflare's `.dev.vars`) are gitignored.
- If a secret leaks, the maintainer revokes it at the provider first, then removes it from the code. Removing it
  from git alone is not enough: it stays in the history.

### Project website (`site/`)
- One set of API rules (`site/shared/api.ts`) is used by both servers, Express (`site/server/`) and the Cloudflare
  Worker (`site/worker/`), so the two can never answer differently.
- The API is **read-only**: `GET`/`HEAD` on `/api/health` and `/api/content`. Every other method returns 405, every
  other path 404. It takes no user input, stores nothing and has no accounts.
- Every response carries security headers: `Content-Security-Policy` (only the site's own scripts, styles, fonts and
  images; `script-src 'self'`, no `eval`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` and
  `Referrer-Policy: strict-origin-when-cross-origin`. A test keeps the static-file headers identical.
- Fonts and images are self-hosted, so the page loads nothing from third parties.

### Web viewer (`web/`)
- A static build that only reads episode and map files from its own origin. It has no backend and no login.
- The viewer's nginx image sends the same kind of Content-Security-Policy (`docker/viewer-nginx.conf`).

### Simulator and training (Python)
- Configs and scenario sets are read with `yaml.safe_load`, and map tiles with `np.load` without pickle.
- **Model checkpoints are pickles.** Stable-Baselines3 checkpoints (`.zip`) can run code when loaded. Load only
  checkpoints you made yourself; never load one from an untrusted source.

### Container images (`docker/`, `deploy/k8s/`)
- All three images run as a non-root user (the simulator as uid 10001, the site as 1000, the viewer on nginx's
  unprivileged image), and the Kubernetes files set `runAsNonRoot: true`.
- Images contain only what they need; `.dockerignore` keeps local files, env files and data caches out of the build.
- The packages on GitHub Packages are public, like the repository (since 2026-12-08).

### GitHub Actions
- Every workflow sets the least `permissions:` it needs (most only `contents: read`).
- Pull requests from forks run without secrets, so the website preview deploy is skipped for them.
- `label.yml` uses `pull_request_target` to add labels, and therefore never checks out or runs the PR's code.
- Dependabot opens monthly updates for the actions and the container base images.
- `security.yml` audits the pinned packages: `pip-audit` on `uv.lock`, and `npm audit --audit-level=high` on the
  viewer and site lockfiles. It runs on every lockfile change and every Monday. An advisory with no fixed release yet
  is ignored by its id only, with the reason next to it in `security.yml` (D256: pillow CVE-2026-137940, until Pillow
  ships a fix). CodeQL and dependency review need
  GitHub Advanced Security on a private repository, so they are not used.

### Data sources
- All map data is public: Copernicus DEM, ESA WorldCover (CC BY 4.0) and OpenStreetMap (ODbL). It is used read-only,
  and no restricted or personal data is used.
- The simulator is a research model, not an operational fire tool. Never use its output for real firefighting decisions.

## Scope
**In scope:**
- Vulnerabilities in this repository's code
- The project website and its API (header bypass, injection, content spoofing)
- Leaks of secrets or tokens (in the code, the git history, the workflow logs or the container images)
- GitHub Actions weaknesses (script injection, too-broad permissions, running untrusted PR code with secrets)
- Container image weaknesses (running as root, secrets inside a layer)
- Dependency vulnerabilities with a real attack path in this project

**Out of scope:**
- Vulnerabilities in third-party services we use (GitHub, Cloudflare, data providers): report them to the provider
- Social engineering attacks
- Denial-of-service attacks
- Forked copies of the repository
- Problems that come only from your own local configuration
- Loading an untrusted checkpoint (a known property of pickle files, see above)
- Realism or physics errors: these are bugs, so report them in a normal issue

## Best practices for contributors
- Never commit API keys, tokens or secrets; keep them in GitHub secrets or a gitignored env file.
- Give workflows only the permissions they need, and never run a PR's code in a job that has secrets.
- Pass untrusted values (PR titles, branch names) to workflow scripts through `env:`, never by putting
  `${{ ... }}` straight into a `run:` script.
- Keep dependencies pinned in the lockfiles. When `security.yml` turns red, bump the affected package and log the
  bump in `PROJECT.md` §16.
- Do not weaken the website's Content-Security-Policy or security headers without a decision row.
- Load only checkpoints and episode files you trust.

See also [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).

Thank you for helping keep this project and its users safe.

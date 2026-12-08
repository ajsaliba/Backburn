# How the engineering tooling works (and where it comes from)

This repository's maintenance tooling follows [World Monitor](https://github.com/koala73/worldmonitor), a large
AGPL-3.0 open-source project maintained by many developers (73 workflows, agent instructions, git hooks, a fix
knowledge base). Decision **D250** (2026-12-08) brought over every World Monitor tool and agentic system that applies
to a Python simulator + React viewer, adapted to this project's rules. This page lists each one: what it does, how to
use it, and the World Monitor original, plus what was left out and why.

## Quick reference

| I want to… | Command or place |
|---|---|
| Turn on the git hooks (once per clone) | `make hooks` (or `git config core.hooksPath .githooks`) |
| Run every local check before pushing | `make verify` (= `make lint check test`) |
| Tell any AI agent how to work here | [`AGENTS.md`](../AGENTS.md) (tool-neutral) → [`CLAUDE.md`](../CLAUDE.md) (full rules) |
| Have a PR reviewed by AI | add the label `claude-review` |
| Review a change myself with the project's lenses | skill `review-wildfire-change` |
| Prove a change works and capture PR screenshots | skill `verify-wildfire` |
| Check whether a problem was already solved | [`docs/solutions/`](solutions/README.md) |
| Know where untrusted input enters | [`docs/security/threat-model.md`](security/threat-model.md) |
| See CI rot (flaky, failing main, slow) | issues labelled `ci-health` (weekly), or `make ci-health` |

## What was adopted

### Agent systems

| Here | What it does | World Monitor original |
|---|---|---|
| [`AGENTS.md`](../AGENTS.md) | Tool-neutral instructions for any coding agent: own the outcome, start safely, the change → code → verification table, landmarks, critical boundaries, which skill to load, UI evidence in PRs, waiting for PR events instead of polling | `AGENTS.md` (same sections) |
| `.claude/skills/review-wildfire-change/` | Review lenses: correctness and physics, contract, architecture, security, performance, simplicity, docs and honesty; key code patterns; findings by severity | `.agents/skills/review-worldmonitor-change/` + `compound-engineering.local.md` (review agents config) |
| `.claude/skills/verify-wildfire/` | Choose the smallest proof, launch the viewer/site, drive it (Playwright), leave evidence in `.claude/verify-evidence/`, report what was and was not covered | `.agents/skills/verify-worldmonitor/` |
| `.github/workflows/claude-review.yml` | Claude Code reviews a PR in GitHub Actions with the review skill, read-only, opt-in by label | automated reviewers CodeRabbit, Greptile, Strix (GitHub Apps) + Claude Code headless in Actions (`sentry-autofix.yml`, `dogfood-weekly.yml`) |
| [`docs/solutions/`](solutions/README.md) | One grep-able file per solved problem (front matter `component`, `problem_type`, `tags`) | `docs/solutions/` |
| Existing, kept: `CLAUDE.md`, 37 skills, 4 subagents, Claude hooks (`guard.py`, `post_edit.py`, `architecture_gate.py`) | The project's own agent setup, older than D250 and stricter than World Monitor's in places (architecture gate on every turn) | `AGENTS.md` folder rules, `.agents/skills/` |

Skills stay in `.claude/skills/` (one location; AGENTS.md tells other agents to read them as Markdown) instead of
World Monitor's `.agents/skills/`.

### Repository governance

| Here | What it does | World Monitor original |
|---|---|---|
| `.github/CODEOWNERS` | Auto-requests the owner's review on team-decision files | `.github/CODEOWNERS` |
| `.github/ISSUE_TEMPLATE/*.yml` | Issue **forms** with required fields; blank issues off; security link to the private advisory form; a project-specific **Realism report** form | `bug_report.yml`, `feature_request.yml`, `new_data_source.yml`, `config.yml` |
| [`docs/security/threat-model.md`](security/threat-model.md) | Components, untrusted inputs, properties relied on, known weaknesses, out of scope | `.oss-scanner/threat_model.md` |
| `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, PR template | Existing; updated for the new tools | same files |

### Local tooling

| Here | What it does | World Monitor original |
|---|---|---|
| `.githooks/pre-commit` | Refuses commits onto a merged/closed PR's branch; unicode safety on staged files; ruff on staged Python | `.husky/pre-commit` |
| `.githooks/pre-push` | Refuses orphan branches and branches > 20 commits past `main`; contract sync + architecture | `.husky/pre-push` (base guard, orphan-branch refusal, scoped checks) |
| `Makefile` | `make help / setup / hooks / lint / test / check / verify / ci-health` | `Makefile` |
| `scripts/check_unicode_safety.py` | Bidirectional-control and zero-width characters refused (Trojan Source) | World Monitor's `check-unicode-safety.mjs` |
| `.markdownlint-cli2.jsonc` + `.github/scripts/markdown_ratchet.py` | The same three markdownlint rules (MD012, MD022, MD032), as a no-new-violations ratchet | `.markdownlint-cli2.jsonc` + `lint:md` |

### GitHub Actions

| Here | What it does | World Monitor original |
|---|---|---|
| `lint.yml` | Unicode safety + Markdown ratchet on PRs | `lint-code.yml` (`docs-lint` job) |
| `codeql.yml` | Daily CodeQL on Python, TypeScript and workflows | `codeql.yml` |
| `ci-health.yml` | Weekly rolling issues for failing main, flaky runs, slowdowns | `ci-health-scan.yml` |
| `contributor-trust.yml` + `contributor-trust-label.yml` | `trust:<verdict>` label on outside contributors' PRs (two stages: `pull_request_target` is blocked in public repos) | `contributor-trust.yml` |
| `claude-review.yml` | AI PR review | see Agent systems |
| `dependabot.yml` | + security-only updates for `uv` and `npm` | `dependabot.yml` (all ecosystems) |
| All workflows | Actions pinned to commit SHAs, least-privilege permissions, concurrency groups, fork guards on crons, timeouts | the conventions every World Monitor workflow follows |

Already here before D250 and equivalent to World Monitor's: CI tests (`ci.yml` ≈ `test.yml`), typecheck
(`site.yml`, `integration.yml` ≈ `typecheck.yml`), dependency audit (`security.yml` ≈ `security-audit.yml`), container
publish (`containers.yml` ≈ `docker-publish.yml`), workflow lint (`workflow-lint.yml`), labeler, PR format and team
rules (`pr-format.yml`, `pr-checks.yml`), release notes, site deploy.

## What was not adopted, and why

| World Monitor tool | Why not here |
|---|---|
| Sentry autofix, Sentry triage skill | No Sentry: the project has no production error stream |
| Weekly dogfood agent on the live site | The site deploy is not live (Cloudflare token problem); revisit once it is |
| Railway / Convex / Vercel deploy, drift and watchdog workflows | Services this project does not use |
| Desktop (Tauri) builds, Rust/Go/Ruby/Python SDK publishing, MCP registry, CLI publishing | No such products |
| Feed, market, oil, SEO, IndexNow, status-page and analytics monitors | Product data pipelines of a news dashboard |
| Stacked-merge guard + orphaned-merge monitor | Stacked PRs are rare here; `CONTRIBUTING.md` already says to retarget a child PR before merging |
| Uphill performance scoreboard | `scripts/benchmark.py` + the fixed budgets in `CLAUDE.md` already play that role |
| Proto generation check | No protobuf; the equivalent is `scripts/check_contract_sync.py` (Python ↔ TypeScript contract) |
| Visual e2e screenshot publishing | The viewer's truth check (`integration.yml`, `web/scripts/truth-check.mjs`) compares cells and units, which is stricter |
| Bot-PR deploy gate, review-token expiry check | No bot PRs or deploy tokens of that kind |
| Translated READMEs, Mintlify docs site | One audience (English); docs are plain Markdown |

## GitHub settings (not in files)

| Setting | State (2026-12-08, D251) |
|---|---|
| Secret `ANTHROPIC_API_KEY` (Settings → Secrets and variables → Actions) | enables `claude-review.yml`; set by the owner |
| Dependabot alerts + security updates (Settings → Code security) | **on** |
| Private vulnerability reporting (Settings → Code security) | **on** (SECURITY.md's preferred channel) |
| `Unicode safety` required on `main` | **on** |
| Ruleset "Protect Main Branch" (no deletion, no force push, binds admins) | **on**, now targets the default branch |
| "Require review from Code Owners" | off on purpose: one collaborator, who owns every listed file |
| `pull_request_target` | not used: GitHub blocks it in public repositories by default ([`docs/solutions/ci-cd/pull-request-target-blocked.md`](solutions/ci-cd/pull-request-target-blocked.md)) |
| GitHub Actions billing | working again; it refused jobs on 2026-11-25 ([`docs/solutions/ci-cd/actions-refused-billing.md`](solutions/ci-cd/actions-refused-billing.md)) |

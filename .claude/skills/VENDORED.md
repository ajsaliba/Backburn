# Vendored third-party skills (D134, proposed 2026-11-08)

Copied unchanged from upstream on 2026-11-08 and reviewed. The text was scanned for hidden instructions, network calls
and install commands; nothing was found beyond links to docs. **No executables were vendored.** The project's own skills are
everything else in this folder.

| Folder(s) | Upstream @ commit | Licence | What was left out |
|---|---|---|---|
| `emil-design-eng` `animation-performance` `review-animations` `improve-animations` `choreograph` `animation-vocabulary` `find-animation-opportunities` `break-ui` `pick-ui-library` | https://github.com/emilkowalski/skills @ `c8a7962` | MIT (`LICENSE-emilkowalski-skills`) | 8 skills not relevant to an R3F console (Expo, Swift, mobile, toasts, …) |
| `impeccable` (SKILL.md + `reference/`) | https://github.com/pbakaus/impeccable @ `687bc38` (`.claude/skills/impeccable`) | Apache-2.0 (`impeccable/LICENSE`, `NOTICE.md`) | `scripts/`: its launcher runs a downloaded platform binary; the skill falls back to reading `PRODUCT.md` / `DESIGN.md` |
| `taste-skill` (SKILL.md + `references/`) | https://github.com/Leonxlnx/taste-skill @ `f6b7657` | MIT (`taste-skill/LICENSE`) | `assets/` (36 MB) and `scripts/` (Node checkers). **Use for `site/` only**, not the simulator viewer |
| `webapp-testing` `frontend-design` | https://github.com/anthropics/skills @ `2c5958e` | Apache-2.0 (`LICENSE.txt` in each) | – |

**To update:** clone the upstream into a scratch folder, diff it against this folder, re-review, copy, and update the
commit in this table.
**Precedence:** project rules (`CLAUDE.md`, the hard rules, D98 "the viewer draws only Python's paths") win over any
vendored skill's advice.

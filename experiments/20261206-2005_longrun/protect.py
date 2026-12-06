"""Protect the existing models before tonight's long run (team 2026-12-06).

record: SHA-256 of every model / checkpoint file under experiments/ that exists NOW (.zip, .pt, .pth, outside tb/),
        written to docs/audit/fine_tuning/MODEL_CHECKSUMS.md + checksums.json here, and each file set read-only
        (Windows `attrib +R`), so tonight's code cannot overwrite them by mistake.
verify: re-hash every recorded file and say "unchanged" or list what changed / disappeared. Run at every STOP.

Nothing is moved or deleted. New models go into NEW folders only.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
LIST = HERE / "checksums.json"
REPORT = ROOT / "docs" / "audit" / "fine_tuning" / "MODEL_CHECKSUMS.md"
SUFFIXES = (".zip", ".pt", ".pth")

# Which run each model belongs to, for the report (the rest are older smokes / experiments, also protected).
_LABELS = {
    "20261125-1532_commander": "lab run (BC → PPO curriculum, D223)",
    "20261205-1413_phase3_dagger": "DAgger clones (phase 3)",
    "20261205-1818_finetune_R1": "R1 fine-tune",
    "20261206-0108_finetune_R2": "R2 fine-tune",
    "20261206-1310_lei": "PPO-LEI round 1: D1 (distilled)",
    "20261206-1531_lei_r1_ppo": "PPO-LEI round 1: M1 (PPO)",
}


def _sha(path: Path) -> str:
    """SHA-256 of a file, read in 4 MB blocks."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _models() -> list[Path]:
    """Every model / checkpoint file under experiments/ (TensorBoard folders excluded)."""
    found = [
        p for p in (ROOT / "experiments").rglob("*")
        if p.is_file() and p.suffix in SUFFIXES and "tb" not in p.parts and HERE not in p.parents
    ]
    return sorted(found)


def record() -> None:
    """Hash, list and set read-only every existing model."""
    rows = []
    for p in _models():
        rel = p.relative_to(ROOT).as_posix()
        rows.append({"path": rel, "bytes": p.stat().st_size, "sha256": _sha(p)})
        subprocess.run(["attrib", "+R", str(p)], check=True)
    at = datetime.now().strftime("%Y-%m-%d %H:%M")
    LIST.write_text(json.dumps({"recorded_at": at, "files": rows}, indent=1), encoding="utf-8")
    lines = [
        "# Model checksums before the long run (2026-12-06)",
        "",
        f"Recorded {at} by `experiments/20261206-2005_longrun/protect.py record`: SHA-256 of every model and checkpoint",
        f"file under `experiments/` ({len(rows)} files, {sum(r['bytes'] for r in rows) / 1e9:.2f} GB). Every file was",
        "set read-only (`attrib +R`). Tonight's new models go into new folders and only read copies of R1's weights.",
        "At every STOP, `protect.py verify` re-hashes them all and the result is written below as an update.",
        "",
        "| run | file | MB | SHA-256 |",
        "|---|---|---|---|",
    ]
    for r in rows:
        run = r["path"].split("/")[1]
        label = _LABELS.get(run, "")
        lines.append(f"| {run}{' (' + label + ')' if label else ''} | `{r['path']}` | {r['bytes'] / 1e6:.1f} | "
                     f"`{r['sha256']}` |")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"recorded {len(rows)} files, set read-only; {REPORT.relative_to(ROOT)}")


def verify(note: str = "") -> bool:
    """Re-hash every recorded file; append the result to the report. True when all unchanged."""
    data = json.loads(LIST.read_text(encoding="utf-8"))
    bad = []
    for r in data["files"]:
        p = ROOT / r["path"]
        if not p.exists():
            bad.append(f"missing: {r['path']}")
        elif _sha(p) != r["sha256"]:
            bad.append(f"CHANGED: {r['path']}")
    at = datetime.now().strftime("%Y-%m-%d %H:%M")
    verdict = "unchanged" if not bad else f"{len(bad)} problem(s)"
    text = f"\n## Update {at}: verify{(' (' + note + ')') if note else ''}\n\n{len(data['files'])} files: **{verdict}**.\n"
    if bad:
        text += "\n" + "\n".join(f"- {b}" for b in bad) + "\n"
    with REPORT.open("a", encoding="utf-8") as f:
        f.write(text)
    print(f"verify: {len(data['files'])} files {verdict}")
    for b in bad:
        print(" ", b)
    return not bad


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "verify"
    if mode == "record":
        record()
    else:
        sys.exit(0 if verify(" ".join(sys.argv[2:])) else 1)

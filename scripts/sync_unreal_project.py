"""Copy the standalone Unreal simulator's source into this repo (unreal/Wildfire/).

    uv run --no-sync python scripts/sync_unreal_project.py                 # from the default project folder
    uv run --no-sync python scripts/sync_unreal_project.py --src "D:/UE/Wildfire" --dry-run

The working Unreal project lives outside the repo (default: Documents/Unreal Projects/Wildfire, with its
own git history). This script mirrors only what is needed to rebuild it, so the GitHub copy stays reviewable:
source, config, content, tools, docs. Never copied: build output (Binaries, Intermediate, Saved,
DerivedDataCache), IDE files, and Data/Tiles (generated from data/maps by Tools/export_tile.py).

Files in unreal/Wildfire/ that no longer exist in the project are deleted, except the generated or
build folders above, so a teammate's local build and exported tiles survive a sync.
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "unreal" / "Wildfire"
DEFAULT_SRC = Path.home() / "Documents" / "Unreal Projects" / "Wildfire"

# What makes up the project (relative to the project folder).
INCLUDE_FILES = [
    "Wildfire.uproject",
    "README.md",
    "CHANGELOG.md",
    ".gitignore",
    ".gitattributes",
    ".vsconfig",
]
INCLUDE_DIRS = ["Source", "Config", "Content", "Tools", "docs"]
# Never copied, never deleted from the destination (local builds and generated tiles).
LOCAL_ONLY = {"Binaries", "Intermediate", "Saved", "DerivedDataCache", ".vs", "Data", ".git"}
SKIP_SUFFIXES = {".pyc", ".sln", ".slnx", ".suo"}


def wanted_files(src: Path) -> list[Path]:
    """Every project file to copy, as paths relative to the project folder."""
    files = [Path(name) for name in INCLUDE_FILES if (src / name).is_file()]
    for folder in INCLUDE_DIRS:
        for path in sorted((src / folder).rglob("*")):
            rel = path.relative_to(src)
            if path.is_file() and path.suffix not in SKIP_SUFFIXES and "__pycache__" not in rel.parts:
                files.append(rel)
    return files


def sync(src: Path, dry_run: bool) -> None:
    """Copy new or changed files, delete files the project no longer has."""
    files = wanted_files(src)
    keep = set(files)
    copied = 0
    for rel in files:
        target = DEST / rel
        if target.exists() and filecmp.cmp(src / rel, target, shallow=False):
            continue
        copied += 1
        print(f"copy   {rel.as_posix()}")
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / rel, target)

    deleted = 0
    if DEST.exists():
        for path in sorted(DEST.rglob("*")):
            rel = path.relative_to(DEST)
            if path.is_file() and rel.parts[0] not in LOCAL_ONLY and rel not in keep:
                deleted += 1
                print(f"delete {rel.as_posix()}")
                if not dry_run:
                    path.unlink()
    verb = "would change" if dry_run else "changed"
    print(
        f"{len(files)} project files, {verb}: {copied} copied, {deleted} deleted -> {DEST.relative_to(ROOT).as_posix()}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--src", type=Path, default=DEFAULT_SRC, help="Unreal project folder (holds Wildfire.uproject)"
    )
    parser.add_argument("--dry-run", action="store_true", help="list the changes without writing")
    args = parser.parse_args()
    if not (args.src / "Wildfire.uproject").is_file():
        raise SystemExit(f"no Wildfire.uproject in {args.src}")
    sync(args.src, args.dry_run)


if __name__ == "__main__":
    main()

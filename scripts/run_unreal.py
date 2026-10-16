"""Build and launch the Unreal Engine 5.8 wildfire simulator (unreal/WildfireSim) from the command line.

    uv run python scripts/run_unreal.py where                # show the Unreal install + project this script uses
    uv run python scripts/run_unreal.py build                # compile the C++ modules (WildfireSimEditor, Win64 Development)
    uv run python scripts/run_unreal.py editor               # open the project in the Unreal Editor (then press Play)
    uv run python scripts/run_unreal.py game                 # run the simulator in its own window, Demo mode
    uv run python scripts/run_unreal.py game --bridge        # ... in Bridge mode: Python drives it on 127.0.0.1:7777
    uv run python scripts/run_unreal.py package              # cook + package a standalone build into unreal/Packaged/

Options: --engine <UE root> (default: $UE_ROOT, then the Epic Games Launcher's install list, then
C:/Program Files/Epic Games/UE_5.8) · --port 7777 · --speed 10 (simulated minutes per second) · --windowed.
`game` and `editor` build first unless --no-build. Needs Unreal Engine 5.8 + Visual Studio 2022 17.14+ (or 2026)
with "Game development with C++" (see unreal/README.md).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "unreal" / "WildfireSim" / "WildfireSim.uproject"
LAUNCHER_LIST = Path("C:/ProgramData/Epic/UnrealEngineLauncher/LauncherInstalled.dat")
DEFAULT_ROOT = Path("C:/Program Files/Epic Games/UE_5.8")
ENGINE_VERSION = "5.8"


def find_engine(explicit: str | None) -> Path:
    """Unreal Engine root folder (the one containing Engine/)."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    if os.environ.get("UE_ROOT"):
        candidates.append(Path(os.environ["UE_ROOT"]))
    if LAUNCHER_LIST.exists():
        try:
            installs = json.loads(LAUNCHER_LIST.read_text(encoding="utf-8")).get("InstallationList", [])
            candidates += [
                Path(i["InstallLocation"]) for i in installs if i.get("AppName") == f"UE_{ENGINE_VERSION}"
            ]
        except (OSError, ValueError, KeyError):
            pass
    candidates.append(DEFAULT_ROOT)
    for root in candidates:
        if (root / "Engine" / "Build" / "BatchFiles" / "Build.bat").exists():
            return root
    raise SystemExit(
        f"Unreal Engine {ENGINE_VERSION} not found (looked in: {', '.join(str(c) for c in candidates)}).\n"
        "Install it from the Epic Games Launcher, or pass --engine / set UE_ROOT to its folder."
    )


def editor_exe(engine: Path) -> Path:
    return engine / "Engine" / "Binaries" / "Win64" / "UnrealEditor.exe"


def build(engine: Path) -> None:
    """Compile the project's C++ modules for the editor (also used by -game)."""
    bat = engine / "Engine" / "Build" / "BatchFiles" / "Build.bat"
    cmd = [
        str(bat),
        "WildfireSimEditor",
        "Win64",
        "Development",
        f"-Project={PROJECT}",
        "-WaitMutex",
        "-NoHotReload",
    ]
    print(">", " ".join(cmd))
    subprocess.run(cmd, check=True)


def sim_flags(args: argparse.Namespace) -> list[str]:
    flags = [f"-WildfireSpeed={args.speed}"]
    if args.bridge:
        flags += ["-WildfireBridge", f"-WildfirePort={args.port}"]
    return flags


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("action", choices=["where", "build", "editor", "game", "package"])
    parser.add_argument("--engine", help="Unreal Engine root (folder that contains Engine/)")
    parser.add_argument(
        "--bridge", action="store_true", help="Bridge mode: wait for Python on 127.0.0.1:--port"
    )
    parser.add_argument("--port", type=int, default=7777)
    parser.add_argument("--speed", type=float, default=10.0, help="simulated minutes shown per second")
    parser.add_argument(
        "--windowed", action="store_true", help="game: 1600x900 window instead of full screen"
    )
    parser.add_argument("--no-build", action="store_true", help="skip compiling before editor/game")
    args = parser.parse_args()

    if sys.platform != "win32":
        print(
            "note: these commands are written for Windows (Win64); adapt Build.bat/UnrealEditor paths elsewhere."
        )
    engine = find_engine(args.engine)
    if args.action == "where":
        print(f"engine : {engine}\neditor : {editor_exe(engine)}\nproject: {PROJECT}")
        return
    if not list((PROJECT.parent / "Content" / "Scenarios").glob("*.json")):
        print("no demo scenarios yet - writing them: uv run python scripts/export_ue_scenarios.py")
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "export_ue_scenarios.py")], cwd=ROOT, check=True
        )
    if args.action == "build" or (args.action in ("editor", "game") and not args.no_build):
        build(engine)
    if args.action == "build":
        return
    if args.action == "editor":
        subprocess.Popen([str(editor_exe(engine)), str(PROJECT), *sim_flags(args)])
        print(
            "Editor starting. Press Play (Alt+P). Bridge flags apply only to -game; in the editor set Mode on the actor."
        )
    elif args.action == "game":
        window = ["-windowed", "-ResX=1600", "-ResY=900"] if args.windowed else []
        cmd = [str(editor_exe(engine)), str(PROJECT), "-game", "-log", *window, *sim_flags(args)]
        print(">", " ".join(cmd))
        subprocess.Popen(cmd)
        if args.bridge:
            print(f"Bridge mode: now run e.g. `uv run python scripts/watch_in_unreal.py --port {args.port}`")
    else:  # package
        uat = engine / "Engine" / "Build" / "BatchFiles" / "RunUAT.bat"
        out = ROOT / "unreal" / "Packaged"
        cmd = [str(uat), "BuildCookRun", f"-project={PROJECT}", "-platform=Win64", "-clientconfig=Development",
               "-build", "-cook", "-stage", "-pak", "-archive", f"-archivedirectory={out}", "-noP4", "-utf8output"]  # fmt: skip
        print(">", " ".join(cmd))
        subprocess.run(cmd, check=True)
        print(f"Packaged into {out} - run Windows/WildfireSim.exe (add -WildfireBridge for Bridge mode).")


if __name__ == "__main__":
    main()

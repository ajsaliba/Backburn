"""Build the Unreal plugin's simulation core WITHOUT Unreal (unreal/core_build → wf_core_server, wf_core_tests).

    uv run python scripts/build_ue_core.py            # configure + build (Release)
    uv run python scripts/build_ue_core.py --test     # ... and run the C++ self-tests

Needs CMake + a C++17 compiler: MSVC (Visual Studio Build Tools, the same compiler Unreal uses) or MinGW g++
(e.g. MSYS2 `C:/msys64/mingw64/bin`). Ninja is used when found. Output: unreal/core_build/build/.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "unreal" / "core_build"
BUILD = SOURCE / "build"
MSYS_BINS = [Path("C:/msys64/mingw64/bin"), Path("C:/msys64/ucrt64/bin"), Path("C:/msys64/clang64/bin")]


def _env_with_toolchain() -> tuple[dict, list[str]]:
    """PATH with a compiler on it, and the extra CMake arguments to select it."""
    env = dict(os.environ)
    if shutil.which("cl"):
        return env, []  # Developer prompt: MSVC is already set up
    for bin_dir in MSYS_BINS:
        if (bin_dir / "g++.exe").exists():
            env["PATH"] = str(bin_dir) + os.pathsep + env["PATH"]
            return env, [f"-DCMAKE_CXX_COMPILER={(bin_dir / 'g++.exe').as_posix()}"]
    if shutil.which("g++") or shutil.which("clang++"):
        return env, []
    raise RuntimeError("no C++ compiler found (install VS Build Tools or MSYS2 mingw-w64-x86_64-gcc)")


def build(quiet: bool = False) -> Path:
    """Configure (once) and build; returns the path of wf_core_server."""
    cmake = shutil.which("cmake") or "C:/Program Files/CMake/bin/cmake.exe"
    env, extra = _env_with_toolchain()
    out = subprocess.DEVNULL if quiet else None
    if not (BUILD / "CMakeCache.txt").exists():
        generator = ["-G", "Ninja"] if shutil.which("ninja", path=env["PATH"]) else []
        subprocess.run(
            [cmake, "-S", str(SOURCE), "-B", str(BUILD), "-DCMAKE_BUILD_TYPE=Release", *generator, *extra],
            check=True, env=env, stdout=out,
        )  # fmt: skip
    subprocess.run([cmake, "--build", str(BUILD), "--config", "Release"], check=True, env=env, stdout=out)
    for name in ("wf_core_server.exe", "wf_core_server", "Release/wf_core_server.exe"):
        if (BUILD / name).exists():
            return BUILD / name
    raise FileNotFoundError("build finished but wf_core_server was not found")


def run_self_tests() -> int:
    """Run wf_core_tests with the current configs (src/config.py → JSON)."""
    sys.path.insert(0, str(ROOT))
    from src.config import load_config

    exe = next(p for p in (BUILD / "wf_core_tests.exe", BUILD / "wf_core_tests") if p.exists())
    with tempfile.TemporaryDirectory() as tmp:
        cfg_path = Path(tmp) / "config.json"
        cfg_path.write_text(json.dumps(load_config()), encoding="utf-8")
        return subprocess.run([str(exe), str(cfg_path)]).returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--test", action="store_true", help="run the C++ self-tests after building")
    args = parser.parse_args()
    print("built", build())
    if args.test:
        sys.exit(run_self_tests())

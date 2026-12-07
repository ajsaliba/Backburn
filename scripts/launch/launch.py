"""One-click launcher for the viewer and the live simulator (Windows first; also works on macOS / Linux).

    python scripts/launch/launch.py replay   # build the viewer if its sources changed, serve it on :4173, open it
    python scripts/launch/launch.py live     # live simulator on :8765 + the viewer on :4173, opened on the Live panel
    python scripts/launch/launch.py dev      # live simulator on :8765 + the Vite dev server on :5173

The .bat files next to this script (Replay.bat, Live.bat, Dev.bat) call it, so a double-click is enough.

What it does, in order:
1. Checks the tools: uv, Python 3.11, Node and npm. A missing one stops it with what to install.
2. Installs / updates the dependencies: `uv sync --extra gis --extra rl --extra speed` (fast when nothing changed) and,
   only when web/package-lock.json changed since the last run (its hash is kept in web/node_modules), `npm ci` for a
   first install or `npm install` (same lockfile versions, never deletes node_modules) afterwards.
   `--no-install` skips this step.
3. Starts the servers one after the other and waits until each one answers on its port, then opens the browser.
4. On Ctrl+C, or when the console window is closed, stops every process it started, children included, and the ports
   are free again. On Windows the children run inside a Job Object that the system kills with the launcher, so even a
   closed window or a crash leaves nothing behind.

Standard library only (it runs before any dependency is installed).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
WINDOWS = os.name == "nt"
LIVE_PORT = 8765
PREVIEW_PORT = 4173
DEV_PORT = 5173
PORT_WAIT_S = 180  # the live server loads the tiles first; a cold build can take a while too
HOST = "127.0.0.1"  # Vite binds "localhost", which Node 17+ may resolve to ::1 only; the port check uses 127.0.0.1
MAX_RESTARTS = 5  # a server that exits by itself is restarted, at most this many times ...
RESTART_WINDOW_S = 600  # ... within this window (a crash loop stops the launcher instead of spinning)

CHILDREN: list[subprocess.Popen] = []


# ---------------------------------------------------------------- Windows: one Job Object for the whole tree


def _job() -> object | None:
    """A Job Object that kills every assigned process (and their children) when the launcher's handle closes."""
    if not WINDOWS:
        return None
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class IoCounters(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

    class BasicLimit(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class ExtendedLimit(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BasicLimit),
            ("IoInfo", IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = ExtendedLimit()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    ok = kernel32.SetInformationJobObject(
        job, 9, ctypes.byref(info), ctypes.sizeof(info)
    )  # 9 = extended limits
    return (kernel32, job) if ok else None


JOB = _job()


def _assign(proc: subprocess.Popen) -> None:
    """Put a started process into the Job Object (its future children follow it)."""
    if JOB is None:
        return
    kernel32, job = JOB
    handle = kernel32.OpenProcess(0x0001 | 0x0100, False, proc.pid)  # PROCESS_TERMINATE | PROCESS_SET_QUOTA
    if handle:
        kernel32.AssignProcessToJobObject(job, handle)
        kernel32.CloseHandle(handle)


# ---------------------------------------------------------------- helpers


def say(msg: str) -> None:
    _log(f"[launch] {msg}")


def fail(msg: str) -> None:
    say(f"STOP: {msg}")
    stop_all()
    if WINDOWS and sys.stdin and sys.stdin.isatty():
        try:
            input("Press Enter to close this window.")
        except EOFError:
            pass
    sys.exit(1)


def exe(name: str) -> str | None:
    """Full path of a command (on Windows npm and npx are .cmd files)."""
    return shutil.which(name + ".cmd") if WINDOWS and name in ("npm", "npx") else shutil.which(name)


def version(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip() or "?"
    except (OSError, subprocess.SubprocessError):
        return ""


def port_busy(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def who_has(port: int) -> str:
    """The process listening on a port (Windows: netstat + tasklist), for a clear message."""
    if not WINDOWS:
        return "another program"
    out = version(["netstat", "-ano", "-p", "TCP"])
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
            pid = parts[4]
            name = version(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"]).split(",")[0].strip('"')
            return f"{name or 'a process'} (PID {pid})"
    return "another program"


def wait_for(port: int, what: str, proc: subprocess.Popen) -> None:
    """Wait until something answers on the port, or the process dies."""
    t0 = time.time()
    while time.time() - t0 < PORT_WAIT_S:
        if proc.poll() is not None:
            fail(f"{what} stopped before it was ready (exit code {proc.returncode}); see the lines above.")
        if port_busy(port):
            say(f"{what} is up on port {port} ({time.time() - t0:.0f} s)")
            return
        time.sleep(0.5)
    fail(f"{what} did not answer on port {port} within {PORT_WAIT_S} s.")


def _quick_edit_off() -> None:
    """Turn off QuickEdit for this console (and so for the servers sharing it).

    Why (2026-12-07): with QuickEdit on, one click in the window starts a text selection and Windows blocks every
    program that writes to the console until the selection ends. Node writes to a console synchronously, so a single
    `vite preview` log line (e.g. "http proxy error" when /api is not running) froze the whole viewer.
    """
    if not WINDOWS:
        return
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.GetStdHandle(-10)  # STD_INPUT_HANDLE
    mode = ctypes.c_uint32()
    if handle and kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        # clear ENABLE_QUICK_EDIT_MODE (0x40), keep ENABLE_EXTENDED_FLAGS (0x80) so the change is applied
        kernel32.SetConsoleMode(handle, (mode.value & ~0x40) | 0x80)


LOG_FILE: Path | None = None
_LOG_LOCK = threading.Lock()


def _open_log(mode: str) -> None:
    """One dated log file per run in logs/launch/ (gitignored): the launcher's and every server's output."""
    global LOG_FILE
    folder = ROOT / "logs" / "launch"
    folder.mkdir(parents=True, exist_ok=True)
    LOG_FILE = folder / f"{time.strftime('%Y-%m-%d_%H%M%S')}_{mode}.log"


def _log(line: str) -> None:
    """Append one line to the log file first, then show it (a console problem never loses the line)."""
    stamped = f"{time.strftime('%H:%M:%S')} {line}"
    with _LOG_LOCK:
        if LOG_FILE is not None:
            with LOG_FILE.open("a", encoding="utf-8", errors="replace") as f:
                f.write(stamped + "\n")
    try:
        print(line, flush=True)
    except (OSError, ValueError):
        pass


def _pump(proc: subprocess.Popen, what: str) -> None:
    """Copy a server's output, line by line, to the log file and the console (runs in its own thread)."""
    assert proc.stdout is not None
    for raw in proc.stdout:
        _log(f"[{what}] {raw.decode('utf-8', 'replace').rstrip()}")


SPECS: dict[int, tuple[list[str], Path, str]] = {}  # id(proc) → how to start it again


def start(cmd: list[str], cwd: Path, what: str) -> subprocess.Popen:
    """Start a server: its own process group, no keyboard input (stdin closed: stray keys such as Vite's `q`
    shortcut cannot reach it), output piped through _pump to the log file and the console."""
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0
    say(f"starting {what}: {' '.join(Path(c).name if i == 0 else c for i, c in enumerate(cmd))}")
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "FORCE_COLOR": "0", "NO_COLOR": "1"}
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        creationflags=flags,
        start_new_session=not WINDOWS,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
    )
    _assign(proc)
    CHILDREN.append(proc)
    SPECS[id(proc)] = (cmd, cwd, what)
    threading.Thread(target=_pump, args=(proc, what), daemon=True).start()
    return proc


def stop_all() -> None:
    """Stop every started process and its children (newest first)."""
    for proc in reversed(CHILDREN):
        if proc.poll() is not None:
            continue
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        else:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except OSError:
                pass
    for proc in CHILDREN:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    CHILDREN.clear()


def tree_hash(paths: list[Path]) -> str:
    """One hash of every file under the paths (names + contents)."""
    h = hashlib.sha256()
    for base in paths:
        files = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for p in files:
            h.update(str(p.relative_to(ROOT)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


# ---------------------------------------------------------------- steps


def check_tools(need_python: bool) -> dict[str, str]:
    tools = {"uv": exe("uv"), "node": exe("node"), "npm": exe("npm")}
    missing = [k for k, v in tools.items() if not v]
    if missing:
        fail(
            "missing "
            + ", ".join(missing)
            + ". Install uv (https://docs.astral.sh/uv/) and Node.js 20+ (https://nodejs.org), "
            "then run this again."
        )
    say(
        f"uv {version([tools['uv'], '--version']).split()[-1]} · node {version([tools['node'], '--version'])} · npm {version([tools['npm'], '--version'])}"
    )
    if need_python:
        py = version([tools["uv"], "run", "--no-sync", "python", "--version"]) or version(
            [tools["uv"], "python", "find", "3.11"]
        )
        if "3.11" not in py and "3.12" not in py:
            say("Python 3.11 not found for the project: uv installs it now")
            if subprocess.run([tools["uv"], "python", "install", "3.11"]).returncode != 0:
                fail("could not install Python 3.11 with uv.")
    return tools  # type: ignore[return-value]


def install(tools: dict[str, str], python: bool) -> None:
    if python:
        say("Python dependencies: uv sync --extra gis --extra rl --extra speed")
        if (
            subprocess.run(
                [tools["uv"], "sync", "--extra", "gis", "--extra", "rl", "--extra", "speed"], cwd=ROOT
            ).returncode
            != 0
        ):
            fail("uv sync failed (see above).")
    lock = WEB / "package-lock.json"
    stamp = WEB / "node_modules" / ".launch-lock-hash"
    want = hashlib.sha256(lock.read_bytes()).hexdigest()
    if stamp.exists() and stamp.read_text().strip() == want:
        say("web dependencies: up to date (package-lock.json unchanged)")
        return
    # npm ci deletes node_modules first: on Windows an editor or a running dev server holding a native file makes it
    # fail half-way and leaves node_modules broken (seen 2026-11-16). So npm ci only for a first install; afterwards
    # npm install, which follows package-lock.json exactly and replaces only what changed.
    first = not (WEB / "node_modules").exists()
    cmd = [tools["npm"], "ci"] if first else [tools["npm"], "install", "--no-audit", "--no-fund"]
    say(
        f"web dependencies: {' '.join(Path(c).stem if i == 0 else c for i, c in enumerate(cmd))} (package-lock.json changed or first run)"
    )
    if subprocess.run(cmd, cwd=WEB).returncode != 0:
        fail(
            "installing the web dependencies failed (see above). Close other windows running the viewer (dev server, editor) and try again."
        )
    stamp.write_text(want)


def build_if_changed(tools: dict[str, str]) -> None:
    """Build the viewer when its sources changed since the last build (hash kept in web/dist)."""
    sources = [
        WEB / "src",
        WEB / "public" / "textures",
        WEB / "index.html",
        WEB / "vite.config.ts",
        WEB / "package-lock.json",
        WEB / "tsconfig.json",
    ]
    want = tree_hash([p for p in sources if p.exists()])
    stamp = WEB / "dist" / ".launch-build-hash"
    if (WEB / "dist" / "index.html").exists() and stamp.exists() and stamp.read_text().strip() == want:
        say("viewer build: up to date")
        return
    say("viewer build: sources changed, npm run build")
    if subprocess.run([tools["npm"], "run", "build"], cwd=WEB).returncode != 0:
        fail("the viewer build failed (see above).")
    stamp.write_text(want)


def free(port: int, what: str) -> None:
    if port_busy(port):
        fail(
            f"port {port} (for {what}) is already used by {who_has(port)}. Close it (or its window) and run this again."
        )


def serve_forever(url: str) -> None:
    say(f"opening {url}")
    webbrowser.open(url)
    say("running. Press Ctrl+C or close this window to stop everything.")
    say(f"log: {LOG_FILE}")
    restarts: list[float] = []
    try:
        while True:
            for i, proc in enumerate(CHILDREN):
                if proc.poll() is None:
                    continue
                cmd, cwd, what = SPECS[id(proc)]
                say(f"{what} exited by itself (exit code {proc.returncode}); restarting it")
                restarts = [t for t in restarts if time.time() - t < RESTART_WINDOW_S] + [time.time()]
                if len(restarts) > MAX_RESTARTS:
                    say(
                        f"more than {MAX_RESTARTS} restarts in {RESTART_WINDOW_S // 60} min; stopping. See the log."
                    )
                    return
                CHILDREN.remove(proc)
                new = start(cmd, cwd, what)
                CHILDREN.remove(new)
                CHILDREN.insert(i, new)  # keep the start order (stop_all stops newest first)
                port = LIVE_PORT if "simulator" in what else (DEV_PORT if "dev" in what else PREVIEW_PORT)
                wait_for(port, what, new)
            time.sleep(0.5)
    except KeyboardInterrupt:
        say("stopping…")
    finally:
        stop_all()
        say("stopped; ports free.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=["replay", "live", "dev"])
    ap.add_argument("--no-install", action="store_true", help="skip uv sync / npm ci")
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser (tests)")
    args = ap.parse_args()
    if args.no_browser:
        webbrowser.open = lambda url: True  # type: ignore[assignment]
    if hasattr(signal, "SIGBREAK"):  # the console window's close button / Ctrl+Break on Windows
        signal.signal(signal.SIGBREAK, lambda *_: (stop_all(), os._exit(0)))
    signal.signal(signal.SIGTERM, lambda *_: (stop_all(), os._exit(0)))

    _quick_edit_off()
    _open_log(args.mode)
    python = args.mode in ("live", "dev")
    tools = check_tools(python)
    if not args.no_install:
        install(tools, python)
    if python:
        free(LIVE_PORT, "the live simulator")
    if args.mode == "dev":
        free(DEV_PORT, "the Vite dev server")
    else:
        free(PREVIEW_PORT, "the viewer")

    if python:
        live = start(
            [tools["uv"], "run", "--no-sync", "python", "-m", "src.server.live", "--port", str(LIVE_PORT)],
            ROOT,
            "the live simulator",
        )
        wait_for(LIVE_PORT, "the live simulator", live)
    if args.mode == "dev":
        vite = start(
            [tools["npm"], "run", "dev", "--", "--port", str(DEV_PORT), "--strictPort", "--host", HOST],
            WEB,
            "the Vite dev server",
        )
        wait_for(DEV_PORT, "the Vite dev server", vite)
        url = f"http://{HOST}:{DEV_PORT}/"
    else:
        build_if_changed(tools)
        preview = start(
            [
                tools["npx"] if "npx" in tools else exe("npx") or "npx",
                "vite",
                "preview",
                "--port",
                str(PREVIEW_PORT),
                "--strictPort",
                "--host",
                HOST,
            ],
            WEB,
            "the viewer",
        )
        wait_for(PREVIEW_PORT, "the viewer", preview)
        url = f"http://{HOST}:{PREVIEW_PORT}/" + ("?panel=live" if args.mode == "live" else "")
    if python:
        try:  # the live server answers its health route (not only the port)
            urllib.request.urlopen(f"http://127.0.0.1:{LIVE_PORT}/api/health", timeout=5).read()
        except OSError:
            say("warning: the live simulator's /api/health did not answer yet")
    serve_forever(url)


if __name__ == "__main__":
    main()

"""SENTRY's hold on the training process: start it, pause and resume its whole process tree, stop it (D228).

Why the whole TREE: train.ps1 starts `uv`, which starts Python, which starts up to 12 simulator workers
(SubprocVecEnv). Pausing only the first process would leave the workers burning CPU; stopping only the first would
leave orphans holding the GPU. So every operation walks parent → children.

How, per operating system (standard library only, nothing to install on a training PC):
- Windows: the child gets its own process group (CREATE_NEW_PROCESS_GROUP) so Ctrl+Break reaches only the training,
  not SENTRY. The tree comes from a Toolhelp32 snapshot (parent id of every process); pause / resume use
  NtSuspendProcess / NtResumeProcess (what Process Explorer's "Suspend" does); kill uses TerminateProcess.
- Linux / macOS: the child starts a new session = its own process group; SIGSTOP / SIGCONT / SIGINT / SIGKILL go to the
  whole group at once with os.killpg.

Pausing keeps the GPU memory allocated (the processes still exist) but uses no CPU or GPU time. COMMANDER's wall-clock
safety stop (`budget.stop_at_hours`, time.monotonic) keeps counting during a pause, so a long pause shortens the run.
"""

from __future__ import annotations

import collections
import os
import signal
import subprocess
import threading
import time
from pathlib import Path

_WINDOWS = os.name == "nt"


class _Supervisor:
    """Runs one command and keeps its last output lines. States:
    not_started → running ⇄ paused → stopping → stopped   (or running → exited by itself)."""

    def __init__(self, command: list[str] | None, cwd: Path, buffer_lines: int, echo: bool = True):
        self.command = command
        self.cwd = cwd
        self.lines: collections.deque[str] = collections.deque(maxlen=buffer_lines)
        self.proc: subprocess.Popen | None = None
        self.state = "watching" if command is None else "not_started"
        self.exit_code: int | None = None
        self.started_at: float | None = None
        self.ended_at: float | None = None
        self._paused_since: float | None = None
        self._paused_total = 0.0
        self._echo = echo
        self._lock = threading.Lock()
        self._on_exit = None  # callback(state, exit_code), set by the agent

    # ---- start and watch ------------------------------------------------------------------------------------------
    def start(self) -> None:
        """Start the command with its output piped to us (shown in this terminal AND kept for the "log" command)."""
        if self.command is None:
            return
        flags: dict = {}
        if _WINDOWS:
            flags["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            flags["start_new_session"] = True
        self.proc = subprocess.Popen(
            self.command,
            cwd=self.cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            **flags,
        )
        self.state, self.started_at = "running", time.time()
        threading.Thread(target=self._pump, name="sentry-output", daemon=True).start()

    def _pump(self) -> None:
        """Copy the child's output line by line; when it ends, record how."""
        assert self.proc is not None and self.proc.stdout is not None
        for raw in self.proc.stdout:
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            self.lines.append(line)
            if self._echo:
                print(line, flush=True)
        code = self.proc.wait()
        with self._lock:
            self.exit_code = code
            self.ended_at = time.time()
            self.state = "stopped" if self.state == "stopping" else "exited"
            if self._paused_since is not None:
                self._paused_total += time.time() - self._paused_since
                self._paused_since = None
            state = self.state
        if self._on_exit:
            self._on_exit(state, code)

    @property
    def paused_since(self) -> float | None:
        """Unix time the current pause started, or None when not paused."""
        return self._paused_since

    def paused_seconds(self) -> float:
        """Total time spent paused so far (the current pause included)."""
        extra = time.time() - self._paused_since if self._paused_since is not None else 0.0
        return self._paused_total + extra

    def tail(self, n: int) -> list[str]:
        """The last n output lines."""
        return list(self.lines)[-n:]

    # ---- commands -------------------------------------------------------------------------------------------------
    def pause(self) -> tuple[bool, str]:
        with self._lock:
            if self.state != "running":
                return False, f"cannot pause: training is {self.state}"
            pids = _suspend_tree(self.proc.pid)
            self.state, self._paused_since = "paused", time.time()
        return True, f"paused ({pids} processes suspended)"

    def resume(self) -> tuple[bool, str]:
        with self._lock:
            if self.state != "paused":
                return False, f"cannot resume: training is {self.state}"
            pids = _resume_tree(self.proc.pid)
            self._paused_total += time.time() - self._paused_since
            self.state, self._paused_since = "running", None
        return True, f"resumed ({pids} processes)"

    def stop(self, grace_s: float) -> tuple[bool, str]:
        """Ask the training to stop (Ctrl+Break / SIGINT); kill the tree if it is still alive after grace_s.

        Returns at once: the reply says "stopping", and the state turns "stopped" when the process has ended."""
        with self._lock:
            if self.state not in ("running", "paused"):
                return False, f"cannot stop: training is {self.state}"
            if self.state == "paused":  # a suspended process cannot react to Ctrl+Break: wake it first
                _resume_tree(self.proc.pid)
                self._paused_total += time.time() - self._paused_since
                self._paused_since = None
            self.state = "stopping"
            pid = self.proc.pid
        _interrupt(pid)
        threading.Thread(
            target=self._kill_later, args=(pid, grace_s), name="sentry-stop", daemon=True
        ).start()
        return True, f"stopping (interrupt sent; killed after {grace_s:.0f} s if still running)"

    def _kill_later(self, pid: int, grace_s: float) -> None:
        assert self.proc is not None
        try:
            self.proc.wait(timeout=grace_s)
        except subprocess.TimeoutExpired:
            _kill_tree(pid)

    def kill(self) -> None:
        """Kill the tree now (SENTRY itself is closing)."""
        if self.proc is not None and self.proc.poll() is None:
            with self._lock:
                if self.state == "paused":
                    _resume_tree(self.proc.pid)
                self.state = "stopping"
            _kill_tree(self.proc.pid)


# ---- process tree, per operating system ---------------------------------------------------------------------------
if _WINDOWS:
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ntdll = ctypes.WinDLL("ntdll")
    _TH32CS_SNAPPROCESS = 0x2
    _PROCESS_TERMINATE = 0x0001
    _PROCESS_SUSPEND_RESUME = 0x0800
    _INVALID_HANDLE = ctypes.c_void_p(-1).value

    class _ProcessEntry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    _kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
    _kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _ntdll.NtSuspendProcess.argtypes = [wintypes.HANDLE]
    _ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]

    def _tree(root: int) -> list[int]:
        """root and all its descendants, parents before children (one snapshot of every process's parent id)."""
        snap = _kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
        if snap in (None, _INVALID_HANDLE):
            return [root]
        children: dict[int, list[int]] = collections.defaultdict(list)
        try:
            entry = _ProcessEntry()
            entry.dwSize = ctypes.sizeof(_ProcessEntry)
            ok = _kernel32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                children[entry.th32ParentProcessID].append(entry.th32ProcessID)
                ok = _kernel32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            _kernel32.CloseHandle(snap)
        order, todo = [], [root]
        while todo:
            pid = todo.pop(0)
            if pid in order:
                continue
            order.append(pid)
            todo += children.get(pid, [])
        return order

    def _each(pids: list[int], access: int, action) -> int:
        """Open each process with `access` and apply action(handle); count the ones that worked."""
        done = 0
        for pid in pids:
            handle = _kernel32.OpenProcess(access, False, pid)
            if not handle:
                continue
            try:
                action(handle)
                done += 1
            finally:
                _kernel32.CloseHandle(handle)
        return done

    def _suspend_tree(root: int) -> int:
        return _each(_tree(root), _PROCESS_SUSPEND_RESUME, _ntdll.NtSuspendProcess)

    def _resume_tree(root: int) -> int:
        return _each(list(reversed(_tree(root))), _PROCESS_SUSPEND_RESUME, _ntdll.NtResumeProcess)

    def _interrupt(root: int) -> None:
        try:
            os.kill(root, signal.CTRL_BREAK_EVENT)  # reaches the child's process group only
        except OSError:
            pass

    def _kill_tree(root: int) -> None:
        _each(_tree(root), _PROCESS_TERMINATE, lambda h: _kernel32.TerminateProcess(h, 1))

else:

    def _group(root: int) -> int | None:
        try:
            return os.getpgid(root)
        except OSError:
            return None

    def _signal_group(root: int, sig: int) -> int:
        group = _group(root)
        if group is None:
            return 0
        try:
            os.killpg(group, sig)
        except OSError:
            return 0
        return 1

    def _suspend_tree(root: int) -> int:
        return _signal_group(root, signal.SIGSTOP)

    def _resume_tree(root: int) -> int:
        return _signal_group(root, signal.SIGCONT)

    def _interrupt(root: int) -> None:
        _signal_group(root, signal.SIGINT)

    def _kill_tree(root: int) -> None:
        _signal_group(root, signal.SIGKILL)

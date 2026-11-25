"""How busy the training PC is: CPU %, RAM, and each NVIDIA GPU (D228). Standard library only.

- CPU: two readings of the system's busy/idle time (Windows GetSystemTimes, Linux /proc/stat); the share of time
  that was not idle between them is the CPU load. The first call has no previous reading, so it reports None.
- RAM: Windows GlobalMemoryStatusEx, Linux /proc/meminfo (MemAvailable).
- GPU: `nvidia-smi --query-gpu=...` when the driver's tool is on PATH (it is with every NVIDIA driver). It takes
  ~0.1 s, so it is asked only every `gpu_every_s`; between two asks the last answer is reused.
Anything unavailable (macOS, no NVIDIA card) is reported as None / an empty list instead of failing.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

_WINDOWS = os.name == "nt"
_GPU_QUERY = "name,utilization.gpu,memory.used,memory.total,temperature.gpu"


class _Machine:
    def __init__(self, machine_every_s: float, gpu_every_s: float):
        self._every, self._gpu_every = machine_every_s, gpu_every_s
        self._last_cpu: tuple[float, float] | None = None  # (busy, total) of the previous reading
        self._cache: dict = {}
        self._cache_t = -1e9
        self._gpus: list[dict] = []
        self._gpu_t = -1e9
        self._smi = shutil.which("nvidia-smi")

    def sample(self) -> dict:
        """{cpu_pct, ram_used_gb, ram_total_gb, gpus: [...]}, at most one fresh reading per interval."""
        now = time.monotonic()
        if now - self._cache_t >= self._every:
            ram = _ram()
            self._cache = {
                "cpu_pct": self._cpu_pct(),
                "ram_used_gb": ram[0] if ram else None,
                "ram_total_gb": ram[1] if ram else None,
            }
            self._cache_t = now
        if self._smi and now - self._gpu_t >= self._gpu_every:
            self._gpus = _gpus(self._smi)
            self._gpu_t = now
        return {**self._cache, "gpus": self._gpus}

    def _cpu_pct(self) -> float | None:
        reading = _cpu_times()
        if reading is None:
            return None
        previous, self._last_cpu = self._last_cpu, reading
        if previous is None:
            return None
        busy, total = reading[0] - previous[0], reading[1] - previous[1]
        return round(100.0 * busy / total, 1) if total > 0 else None


if _WINDOWS:
    import ctypes
    from ctypes import wintypes

    class _MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", wintypes.DWORD),
            ("dwMemoryLoad", wintypes.DWORD),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    def _cpu_times() -> tuple[float, float] | None:
        idle, kernel, user = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
        if not ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
        ):
            return None
        total = kernel.value + user.value  # kernel time includes the idle time
        return float(total - idle.value), float(total)

    def _ram() -> tuple[float, float] | None:
        status = _MemoryStatus()
        status.dwLength = ctypes.sizeof(_MemoryStatus)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
        gb = 1024**3
        return round((status.ullTotalPhys - status.ullAvailPhys) / gb, 1), round(status.ullTotalPhys / gb, 1)

else:

    def _cpu_times() -> tuple[float, float] | None:
        try:
            fields = [float(x) for x in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:]]
        except (OSError, ValueError):
            return None
        idle = fields[3] + (fields[4] if len(fields) > 4 else 0.0)  # idle + iowait
        return sum(fields) - idle, sum(fields)

    def _ram() -> tuple[float, float] | None:
        try:
            info = {
                k: float(v.split()[0])
                for k, v in (ln.split(":", 1) for ln in Path("/proc/meminfo").read_text().splitlines())
            }
        except (OSError, ValueError):
            return None
        kb = 1024**2
        total, available = info.get("MemTotal"), info.get("MemAvailable")
        if not total or available is None:
            return None
        return round((total - available) / kb, 1), round(total / kb, 1)


def _gpus(smi: str) -> list[dict]:
    """One dict per GPU from nvidia-smi, or [] if it fails (driver busy, no GPU)."""
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if _WINDOWS else {}
    try:
        out = subprocess.run(
            [smi, f"--query-gpu={_GPU_QUERY}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
            **flags,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    gpus = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 5:
            continue
        gpus.append(
            {
                "name": parts[0],
                "util_pct": _num(parts[1]),
                "mem_used_mb": _num(parts[2]),
                "mem_total_mb": _num(parts[3]),
                "temp_c": _num(parts[4]),
            }
        )
    return gpus


def _num(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None

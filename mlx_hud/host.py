"""Optional read-only GPU counters, plus host-wide samples."""

import ctypes
import platform
import subprocess
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from time import monotonic, time

import psutil

try:
    _native = ctypes.CDLL(str(Path(__file__).with_name("sensors.dylib")))
    for func in (_native.hud_gpu_usage, _native.hud_gpu_energy):
        func.restype = ctypes.c_double
        func.argtypes = []
except (OSError, AttributeError):
    _native = None


def energy():
    val = _native.hud_gpu_energy() if _native else -1
    return val if val >= 0 else None


def difference(prev, curr, seconds):
    if prev is None or curr is None or seconds <= 0 or curr <= prev:
        return None
    delta = curr - prev
    return round(delta, 6) if delta / seconds < 500 else None


def hardware():
    chip = platform.machine()
    if platform.system() == "Darwin":
        try:
            chip = subprocess.check_output(
                ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2,
            ).strip()
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        mlx, lm = version("mlx"), version("mlx-lm")
    except PackageNotFoundError:
        mlx = lm = None
    return {
        "chip": chip,
        "cores": psutil.cpu_count(),
        "memory": psutil.virtual_memory().total,
        "os": platform.mac_ver()[0] or platform.system(),
        "mlx": mlx,
        "lm": lm,
    }


class Monitor:
    def __init__(self):
        self.prev = (monotonic(), energy())
        psutil.cpu_percent()

    def sample(self):
        now, e = monotonic(), energy()
        duration = now - self.prev[0]
        delta = difference(self.prev[1], e, duration) if 0.1 <= duration <= 3 else None
        self.prev = (now, e)
        gpu = _native.hud_gpu_usage() if _native else -1
        mem = psutil.virtual_memory()
        try:
            swap = psutil.swap_memory().used
        except (OSError, RuntimeError, NotImplementedError):
            swap = None
        return {
            "at": time(),
            "cpu": psutil.cpu_percent(),
            "gpu": gpu if gpu >= 0 else None,
            "gpu_w": round(delta / duration, 3) if delta is not None else None,
            "ram": mem.total - mem.available,
            "swap": swap,
        }

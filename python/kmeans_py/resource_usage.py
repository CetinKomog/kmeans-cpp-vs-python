"""resource_usage.py — sürecin tepe bellek kullanımını (peak RSS) işletim sisteminden okur.

  Linux  : /proc/self/status içindeki VmHWM ("high water mark")
  Windows: psutil → memory_info().peak_wset
  macOS  : resource.getrusage(RUSAGE_SELF).ru_maxrss (bayt)
Okunamazsa 0 döner.
"""
import sys


def peak_rss_bytes() -> int:
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/self/status", encoding="ascii") as f:
                for line in f:
                    if line.startswith("VmHWM:"):
                        return int(line.split()[1]) * 1024
        except OSError:
            pass
    if sys.platform == "win32":
        try:
            import psutil
            return int(psutil.Process().memory_info().peak_wset)
        except Exception:
            return 0
    try:
        import resource
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(r) if sys.platform == "darwin" else int(r) * 1024
    except Exception:
        return 0

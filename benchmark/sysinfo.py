#!/usr/bin/env python3
"""sysinfo.py — deney ortamının donanım/yazılım bilgilerini komutlarla otomatik toplar.

Linux: lscpu, /proc/meminfo, /etc/os-release   macOS: sysctl, sw_vers   Windows: PowerShell (CIM)
Ayrıca: derleyici (g++ --version), Python ve NumPy sürümleri.
Çıktı: results/system_info.json
"""
import json
import os
import platform
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def sh(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def linux_info(info):
    lscpu = sh(["lscpu"])
    fields = {}
    for line in lscpu.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fields[k.strip()] = v.strip()
    info["cpu_model"] = fields.get("Model name", "")
    info["cpu_logical_cores"] = fields.get("CPU(s)", "")
    info["cpu_threads_per_core"] = fields.get("Thread(s) per core", "")
    info["cpu_max_mhz"] = fields.get("CPU max MHz", "")
    info["cache_l1d"] = fields.get("L1d cache", "")
    info["cache_l2"] = fields.get("L2 cache", "")
    info["cache_l3"] = fields.get("L3 cache", "")
    info["hypervisor"] = fields.get("Hypervisor vendor", "")
    info["virtualization_type"] = fields.get("Virtualization type", "")
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal"):
                    info["ram_gb"] = round(int(line.split()[1]) / 1024 / 1024, 2)
    except OSError:
        pass
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    info["os"] = line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    info["kernel"] = platform.release()
    info["raw_lscpu"] = lscpu


def mac_info(info):
    info["cpu_model"] = sh(["sysctl", "-n", "machdep.cpu.brand_string"])
    info["cpu_logical_cores"] = sh(["sysctl", "-n", "hw.logicalcpu"])
    mem = sh(["sysctl", "-n", "hw.memsize"])
    info["ram_gb"] = round(int(mem) / 1024 ** 3, 2) if mem.isdigit() else ""
    info["os"] = "macOS " + sh(["sw_vers", "-productVersion"])
    info["kernel"] = platform.release()


def windows_info(info):
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if ps:
        info["cpu_model"] = sh([ps, "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"])
        info["cpu_logical_cores"] = sh([ps, "-NoProfile", "-Command",
                                        "(Get-CimInstance Win32_Processor).NumberOfLogicalProcessors"])
        mem = sh([ps, "-NoProfile", "-Command", "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"])
        info["ram_gb"] = round(int(mem) / 1024 ** 3, 2) if mem.isdigit() else ""
        info["os"] = sh([ps, "-NoProfile", "-Command", "(Get-CimInstance Win32_OperatingSystem).Caption"])
    info["kernel"] = platform.version()


def main():
    info = {"platform": platform.system(), "machine": platform.machine(), "hostname_hidden": True}
    if info["platform"] == "Linux":
        linux_info(info)
    elif info["platform"] == "Darwin":
        mac_info(info)
    elif info["platform"] == "Windows":
        windows_info(info)
    if not info.get("cpu_model"):
        info["cpu_model"] = platform.processor()

    cxx = os.environ.get("CXX", "g++")
    info["cxx"] = cxx
    info["cxx_version"] = sh([cxx, "--version"]).splitlines()[0] if sh([cxx, "--version"]) else "BULUNAMADI"
    info["cxx_flags_main"] = "-std=c++17 -O2"
    info["cxx_flags_extra"] = "-std=c++17 -O0"
    info["python_impl"] = platform.python_implementation()
    info["python_version"] = platform.python_version()
    try:
        import numpy
        info["numpy_version"] = numpy.__version__
    except ImportError:
        info["numpy_version"] = "yok"
    for mod in ["matplotlib", "pandas", "psutil"]:
        try:
            info[f"{mod}_version"] = __import__(mod).__version__
        except ImportError:
            info[f"{mod}_version"] = "yok"

    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    path = os.path.join(ROOT, "results", "system_info.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
    for k, v in info.items():
        if k != "raw_lscpu":
            print(f"{k:>22}: {v}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""measure_compile.py — derleme / başlatma süreleri (her biri 3 tekrar).

C++   : tüm programın g++ -std=c++17 ile -O0 ve -O2 derlenme süresi (duvar saati + CPU).
Python: (a) yorumlayıcının boş başlatma süresi  (python -c pass)
        (b) kaynak kodun bytecode'a derlenmesi   (python -m compileall -f; .pyc yeniden üretilir)
        (c) paketin içe aktarılması (import)     (bytecode önbellekte iken)
        (d) NumPy'nin içe aktarılması
Çıktı: results/compile_times.csv
"""
import csv
import os
import platform
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from measure import run_measured  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CXX = os.environ.get("CXX", "g++")
PY = sys.executable
REPS = 3


def main():
    cpp = os.path.join(ROOT, "cpp")
    srcs = [os.path.join(cpp, "src", f) for f in ["main.cpp", "KMeans.cpp", "DataLoader.cpp", "ResourceUsage.cpp"]]
    tmp = tempfile.mkdtemp()
    exe = ".exe" if platform.system() == "Windows" else ""
    rows = []
    for rep in range(1, REPS + 1):
        for opt in ["O0", "O2"]:
            cmd = [CXX, "-std=c++17", f"-{opt}", "-I" + os.path.join(cpp, "include"), *srcs,
                   "-o", os.path.join(tmp, f"k_{opt}{exe}")]
            if platform.system() == "Windows":
                cmd.append("-lpsapi")
            m = run_measured(cmd)
            assert m["returncode"] == 0, m["stderr"]
            rows.append(("cpp", f"g++ -{opt} derleme", rep, m))
        pydir = os.path.join(ROOT, "python")
        rows.append(("python", "yorumlayıcı başlatma", rep, run_measured([PY, "-c", "pass"])))
        rows.append(("python", "bytecode derleme (compileall -f)", rep,
                     run_measured([PY, "-m", "compileall", "-f", "-q", os.path.join(pydir, "kmeans_py")])))
        rows.append(("python", "paket import (kmeans_py)", rep,
                     run_measured([PY, "-c", "import kmeans_py"], cwd=pydir)))
        rows.append(("python", "NumPy import", rep, run_measured([PY, "-c", "import numpy"])))
    shutil.rmtree(tmp, ignore_errors=True)

    path = os.path.join(ROOT, "results", "compile_times.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["lang", "step", "rep", "wall_s", "user_s", "sys_s"])
        for lang, step, rep, m in rows:
            w.writerow([lang, step, rep, f"{m['wall_s']:.4f}", f"{m['user_s']:.4f}", f"{m['sys_s']:.4f}"])
            print(f"{lang:>6} | {step:<34} | tekrar {rep} | {m['wall_s']:.3f} s")
    print("yazıldı:", path)


if __name__ == "__main__":
    main()

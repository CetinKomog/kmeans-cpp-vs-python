#!/usr/bin/env python3
"""run_all.py — tüm deneyi tek komutla baştan sona yeniden çalıştırır.

  python run_all.py              # tam deney (4 veri boyutu × 3 tekrar) + grafikler + rapor
  python run_all.py --quick      # hızlı deneme (10.000 ve 50.000 nokta, 1 tekrar) — results/quick_test/ klasörüne yazar
  python run_all.py --no-report  # Word raporunu yeniden üretme

Adımlar: sistem bilgisi → veri üretimi → C++ derleme → derleme süresi ölçümü → kod satırı sayımı →
Python nesne boyutları → süre/bellek ölçümleri → doğruluk kontrolü → özet tablolar → grafikler →
(diyagramlar, Graphviz varsa) → Word raporu.
"""
import argparse
import os
import platform
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def step(title, cmd, cwd=ROOT):
    print(f"\n=== {title} ===", flush=True)
    t0 = time.perf_counter()
    r = subprocess.run(cmd, cwd=cwd)
    if r.returncode != 0:
        sys.exit(f"HATA: '{title}' adımı başarısız oldu (çıkış kodu {r.returncode}).")
    print(f"--- {title}: {time.perf_counter() - t0:.1f} s", flush=True)


def build_cpp():
    cxx = os.environ.get("CXX", "g++")
    if not shutil.which(cxx):
        sys.exit(f"HATA: C++ derleyicisi bulunamadı ({cxx}). README.md'deki kurulum adımlarına bakın.")
    cpp = os.path.join(ROOT, "cpp")
    os.makedirs(os.path.join(cpp, "build"), exist_ok=True)
    exe = ".exe" if platform.system() == "Windows" else ""
    srcs = [os.path.join("src", f) for f in ["main.cpp", "KMeans.cpp", "DataLoader.cpp", "ResourceUsage.cpp"]]
    libs = ["-lpsapi"] if platform.system() == "Windows" else []
    for opt in ["O2", "O0"]:
        step(f"C++ derleme (-{opt})", [cxx, "-std=c++17", f"-{opt}", "-Wall", "-Wextra", "-Iinclude", *srcs,
                                      "-o", os.path.join("build", f"kmeans_{opt}{exe}"), *libs], cwd=cpp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="hızlı deneme: küçük veri, 1 tekrar")
    ap.add_argument("--no-report", action="store_true", help="Word raporunu üretme")
    args = ap.parse_args()

    bench = lambda name: os.path.join(ROOT, "benchmark", name)  # noqa: E731
    t0 = time.perf_counter()
    if args.quick:  # asıl sonuçlara (results/) dokunmaz; results/quick_test/ klasörüne yazar
        qdir = os.path.join(ROOT, "results", "quick_test")
        step("Veri üretimi", [PY, bench("generate_data.py")])
        build_cpp()
        step("Hızlı ölçüm (test)", [PY, bench("run_benchmarks.py"), "--sizes", "10000", "50000", "--reps", "1",
                                    "--out", qdir])
        step("Doğruluk kontrolü (test)", [PY, bench("check_correctness.py"), "--dir", qdir])
        print(f"\nHızlı test bitti. Sonuçlar: {qdir} (asıl results/ dosyaları değişmedi).")
        return
    step("Sistem bilgisi", [PY, bench("sysinfo.py")])
    step("Veri üretimi", [PY, bench("generate_data.py")])
    build_cpp()
    step("Derleme/başlatma süreleri", [PY, bench("measure_compile.py")])
    step("Kod satırı sayımı", [PY, bench("count_loc.py")])
    step("Python nesne boyutları", [PY, bench("object_sizes.py")])
    step("Süre / bellek / CPU ölçümleri", [PY, bench("run_benchmarks.py")])
    step("Doğruluk kontrolü", [PY, bench("check_correctness.py")])
    step("Özet tablolar", [PY, bench("summarize.py")])
    step("Grafikler", [PY, bench("make_figures.py")])
    if shutil.which("dot"):
        diag = os.path.join(ROOT, "report", "diagrams")
        for name, out in [("uml_siniflar.dot", "uml_sinif_diyagrami.png"), ("akis_diyagrami.dot", "akis_diyagrami.png")]:
            step(f"Diyagram: {name}", ["dot", "-Tpng", "-Gdpi=200", os.path.join(diag, name), "-o",
                                       os.path.join(ROOT, "report", "figures", out)])
    if not args.no_report:
        step("Word raporu", [PY, os.path.join(ROOT, "report", "build_report.py")])
    print(f"\nTamamlandı: {(time.perf_counter() - t0) / 60:.1f} dk")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""run_benchmarks.py — tüm çalışma süresi / bellek / CPU deneylerini çalıştırır.

Her yapılandırma her N için --reps kez (varsayılan 3) çalıştırılır. Tekrar döngüsü en dışta
olduğundan (tekrar → N → yapılandırma), makinedeki geçici yük dalgalanmaları tüm
yapılandırmalara eşit dağılır. Ölçümden önce her yapılandırma en küçük veriyle bir kez
"ısınma" amaçlı çalıştırılır (kaydedilmez).

Çıktılar:
  results/raw_results.csv   her çalıştırma bir satır
  results/runs.jsonl        programların ham JSON çıktıları (merkezler dahil; doğruluk kontrolü için)
  results/trace_mem.csv     Python tracemalloc bellek ölçümleri
"""
import argparse
import csv
import json
import os
import platform
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from measure import run_measured  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(ROOT, "data")
RESULTS = os.path.join(ROOT, "results")
EXE = ".exe" if platform.system() == "Windows" else ""
PY = sys.executable
SIZES = [10_000, 50_000, 100_000, 500_000]

# (deney, yapılandırma, dil, varyant, optimizasyon, çağrı biçimi, metrik)
CONFIGS = [
    # Ana deney: Öklid
    ("main", "cpp_O2", "cpp", "cpp", "O2", "virtual", "euclidean"),
    ("main", "cpp_O0", "cpp", "cpp", "O0", "virtual", "euclidean"),
    ("main", "py_oop", "python", "oop", "-", "method", "euclidean"),
    ("main", "py_slots", "python", "slots", "-", "method", "euclidean"),
    ("main", "py_numpy", "python", "numpy", "-", "vectorized", "euclidean"),
    # Ek deney: sanal çağrı / metot çağrısı maliyeti
    ("dispatch", "cpp_O2_template", "cpp", "cpp", "O2", "template", "euclidean"),
    ("dispatch", "cpp_O2_direct", "cpp", "cpp", "O2", "direct", "euclidean"),
    ("dispatch", "cpp_O0_template", "cpp", "cpp", "O0", "template", "euclidean"),
    ("dispatch", "cpp_O0_direct", "cpp", "cpp", "O0", "direct", "euclidean"),
    ("dispatch", "py_inline", "python", "inline", "-", "inline", "euclidean"),
    # Ek deney: Manhattan mesafesi
    ("manhattan", "cpp_O2", "cpp", "cpp", "O2", "virtual", "manhattan"),
    ("manhattan", "cpp_O2_template", "cpp", "cpp", "O2", "template", "manhattan"),
    ("manhattan", "py_oop", "python", "oop", "-", "method", "manhattan"),
    ("manhattan", "py_numpy", "python", "numpy", "-", "vectorized", "manhattan"),
]

FIELDS = ["experiment", "config", "lang", "variant", "opt", "dispatch", "metric", "n", "rep",
          "read_s", "fit_s", "wall_s", "user_s", "sys_s", "cpu_pct", "peak_rss_mb", "inertia",
          "sizeof_point"]


def build_cmd(cfg, n, k, iters):
    _, _, lang, variant, opt, dispatch, metric = cfg
    data = os.path.join(DATA, f"points_{n}.csv")
    if lang == "cpp":
        exe = os.path.join(ROOT, "cpp", "build", f"kmeans_{opt}{EXE}")
        return [exe, "--data", data, "--k", str(k), "--iters", str(iters), "--metric", metric,
                "--dispatch", dispatch]
    return [PY, os.path.join(ROOT, "python", "main.py"), "--data", data, "--variant", variant,
            "--metric", metric, "--k", str(k), "--iters", str(iters)]


def run_one(cfg, n, k, iters):
    cmd = build_cmd(cfg, n, k, iters)
    m = run_measured(cmd)
    if m["returncode"] != 0:
        raise RuntimeError(f"başarısız: {' '.join(cmd)}\n{m['stderr']}")
    out = json.loads(m["stdout"].strip().splitlines()[-1])
    return m, out


def warm_page_cache(sizes):
    """Veri dosyalarını bir kez okuyarak işletim sistemi önbelleğine al (disk etkisini eşitler)."""
    for n in sizes:
        with open(os.path.join(DATA, f"points_{n}.csv"), "rb") as f:
            while f.read(1 << 20):
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--sizes", type=int, nargs="+", default=SIZES)
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--iters", type=int, default=20)
    ap.add_argument("--experiments", nargs="+", default=["main", "dispatch", "manhattan"])
    ap.add_argument("--out", default=RESULTS, help="çıktı klasörü (varsayılan: results/)")
    # Komut süresi sınırlı ortamlarda deneyi parçalara bölmek için (yöntem aynı kalır):
    ap.add_argument("--only-rep", type=int, default=None, help="yalnızca bu tekrar numarasını çalıştır")
    ap.add_argument("--append", action="store_true", help="mevcut CSV/JSONL dosyalarına ekle")
    ap.add_argument("--no-warmup", action="store_true", help="ısınma çalıştırmalarını atla")
    ap.add_argument("--no-trace", action="store_true", help="tracemalloc bölümünü atla")
    ap.add_argument("--trace-only", action="store_true", help="yalnızca tracemalloc bölümünü çalıştır")
    ap.add_argument("--max-run-seconds", type=float, default=900.0,
                    help="tek bir çalıştırma bu süreyi aşarsa uyarı verilir (ödev: 15 dk)")
    args = ap.parse_args()

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    configs = [c for c in CONFIGS if c[0] in args.experiments]
    sizes = sorted(args.sizes)
    warm_page_cache(sizes)
    reps = [args.only_rep] if args.only_rep else list(range(1, args.reps + 1))

    if not args.no_warmup and not args.trace_only:
        print("Isınma çalıştırmaları (kaydedilmez)...", flush=True)
        for cfg in configs:
            run_one(cfg, sizes[0], args.k, args.iters)

    raw_path = os.path.join(out_dir, "raw_results.csv")
    runs_path = os.path.join(out_dir, "runs.jsonl")
    total = len(reps) * len(sizes) * len(configs)
    done = 0
    t_start = time.perf_counter()
    mode = "a" if args.append else "w"
    if args.trace_only:
        total = 0
    # --trace-only: süre dosyalarına dokunma (ekleme kipinde açılır, hiçbir şey yazılmaz)
    raw_mode = "a" if (args.append or args.trace_only) else "w"
    new_file = not (raw_mode == "a" and os.path.exists(raw_path))
    with open(raw_path, raw_mode, newline="", encoding="utf-8") as fraw, open(runs_path, raw_mode, encoding="utf-8") as fj:
        w = csv.DictWriter(fraw, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        for rep in (reps if not args.trace_only else []):
            for n in sizes:
                for cfg in configs:
                    m, out = run_one(cfg, n, args.k, args.iters)
                    cpu = m["user_s"] + m["sys_s"]
                    row = {
                        "experiment": cfg[0], "config": cfg[1], "lang": cfg[2], "variant": cfg[3],
                        "opt": cfg[4], "dispatch": cfg[5], "metric": cfg[6], "n": n, "rep": rep,
                        "read_s": f"{out['read_s']:.6f}", "fit_s": f"{out['fit_s']:.6f}",
                        "wall_s": f"{m['wall_s']:.6f}", "user_s": f"{m['user_s']:.4f}",
                        "sys_s": f"{m['sys_s']:.4f}", "cpu_pct": f"{100.0 * cpu / m['wall_s']:.1f}",
                        "peak_rss_mb": f"{out['peak_rss_bytes'] / 2**20:.2f}", "inertia": repr(out["inertia"]),
                        "sizeof_point": out.get("sizeof_point", ""),
                    }
                    w.writerow(row)
                    fraw.flush()
                    out.update({"experiment": cfg[0], "config": cfg[1], "rep": rep})
                    fj.write(json.dumps(out) + "\n")
                    done += 1
                    flag = "  <-- UYARI: süre sınırı aşıldı!" if m["wall_s"] > args.max_run_seconds else ""
                    print(f"[{done}/{total}] tekrar {rep} N={n:>7} {cfg[0]:>9}/{cfg[1]:<16} {cfg[6]:<9} "
                          f"fit={out['fit_s']:.4f}s rss={out['peak_rss_bytes'] / 2**20:.1f}MB{flag}", flush=True)

    # Python nesne belleği (tracemalloc) — yalnızca yükleme; 3 tekrar
    trace_path = os.path.join(out_dir, "trace_mem.csv")
    if args.no_trace:
        print(f"Bitti (tracemalloc atlandı): {(time.perf_counter() - t_start) / 60:.1f} dk.")
        return
    new_trace = not (args.append and os.path.exists(trace_path))
    with open(trace_path, mode, newline="", encoding="utf-8") as ft:
        w = csv.DictWriter(ft, fieldnames=["variant", "n", "rep", "traced_current_bytes",
                                           "traced_peak_bytes", "bytes_per_point"])
        if new_trace:
            w.writeheader()
        for rep in reps:
            for n in sizes:
                for variant in ["oop", "slots", "numpy"]:
                    cmd = [PY, os.path.join(ROOT, "python", "main.py"), "--data",
                           os.path.join(DATA, f"points_{n}.csv"), "--variant", variant, "--trace-mem"]
                    m = run_measured(cmd)
                    out = json.loads(m["stdout"].strip().splitlines()[-1])
                    w.writerow({"variant": variant, "n": n, "rep": rep,
                                "traced_current_bytes": out["traced_current_bytes"],
                                "traced_peak_bytes": out["traced_peak_bytes"],
                                "bytes_per_point": f"{out['bytes_per_point']:.3f}"})
                    print(f"tracemalloc tekrar {rep} N={n} {variant}: {out['bytes_per_point']:.1f} B/nokta", flush=True)

    print(f"Bitti: {(time.perf_counter() - t_start) / 60:.1f} dk. Çıktılar: {raw_path}, {runs_path}, {trace_path}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""summarize.py — ham ölçümlerden özet tablolar üretir (ortalama, örneklem standart sapması).

Girdi : results/raw_results.csv, results/trace_mem.csv, results/compile_times.csv
Çıktı : results/summary.csv          her (deney, yapılandırma, metrik, N) için ort./std
        results/speedup.csv          ana deneyde hızlanma oranları
        results/scaling.csv          log-log eğim + mesafe hesabı başına süre (ns)
        results/memory_model.csv     tepe bellek ~ a + b·N doğrusal modeli (b: bayt/nokta)
        results/trace_mem_summary.csv
        results/compile_summary.csv
        results/dispatch_summary.csv
        results/manhattan_summary.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RES = os.path.join(ROOT, "results")
METRICS = ["read_s", "fit_s", "wall_s", "user_s", "sys_s", "cpu_pct", "peak_rss_mb"]
K, ITERS = 8, 20


def main():
    raw = pd.read_csv(os.path.join(RES, "raw_results.csv"))
    keys = ["experiment", "config", "lang", "variant", "opt", "dispatch", "metric", "n"]
    g = raw.groupby(keys, sort=False)
    summ = g[METRICS].agg(["mean", "std", "min", "max"])
    summ.columns = [f"{a}_{b}" for a, b in summ.columns]
    summ["reps"] = g.size()
    summ = summ.reset_index()
    summ["fit_cv_pct"] = 100 * summ["fit_s_std"] / summ["fit_s_mean"]
    summ["ns_per_distance"] = 1e9 * summ["fit_s_mean"] / (summ["n"] * K * ITERS)
    summ.to_csv(os.path.join(RES, "summary.csv"), index=False, float_format="%.6g")

    def m(cfg, n, col="fit_s_mean", exp="main", metric="euclidean"):
        row = summ[(summ.experiment == exp) & (summ.config == cfg) & (summ.n == n) & (summ.metric == metric)]
        return float(row[col].iloc[0])

    sizes = sorted(summ.n.unique())
    # Hızlanma oranları (büyük / küçük süre)
    sp = []
    for n in sizes:
        sp.append({
            "n": n,
            "py_oop_over_cpp_O2": m("py_oop", n) / m("cpp_O2", n),
            "py_slots_over_cpp_O2": m("py_slots", n) / m("cpp_O2", n),
            "py_numpy_over_cpp_O2": m("py_numpy", n) / m("cpp_O2", n),
            "cpp_O0_over_cpp_O2": m("cpp_O0", n) / m("cpp_O2", n),
            "py_oop_over_py_numpy": m("py_oop", n) / m("py_numpy", n),
            "py_oop_over_cpp_O0": m("py_oop", n) / m("cpp_O0", n),
            "wall_py_oop_over_cpp_O2": m("py_oop", n, "wall_s_mean") / m("cpp_O2", n, "wall_s_mean"),
            "read_py_oop_over_cpp_O2": m("py_oop", n, "read_s_mean") / m("cpp_O2", n, "read_s_mean"),
            "rss_py_oop_over_cpp_O2": m("py_oop", n, "peak_rss_mb_mean") / m("cpp_O2", n, "peak_rss_mb_mean"),
        })
    pd.DataFrame(sp).to_csv(os.path.join(RES, "speedup.csv"), index=False, float_format="%.4g")

    # Ölçeklenebilirlik: log10(süre) = a + b·log10(N) → b ≈ 1 ise doğrusal
    sc = []
    main_cfgs = ["cpp_O2", "cpp_O0", "py_oop", "py_slots", "py_numpy"]
    for cfg in main_cfgs:
        t = np.array([m(cfg, n) for n in sizes])
        r = np.array([m(cfg, n, "peak_rss_mb_mean") for n in sizes])
        slope_t, _ = np.polyfit(np.log10(sizes), np.log10(t), 1)
        slope_r, _ = np.polyfit(np.log10(sizes), np.log10(r), 1)
        sc.append({"config": cfg, "loglog_slope_fit_time": slope_t, "loglog_slope_peak_rss": slope_r,
                   "time_ratio_500k_over_10k": t[-1] / t[0], "n_ratio": sizes[-1] / sizes[0],
                   "ns_per_distance_10k": 1e9 * t[0] / (sizes[0] * K * ITERS),
                   "ns_per_distance_500k": 1e9 * t[-1] / (sizes[-1] * K * ITERS)})
    pd.DataFrame(sc).to_csv(os.path.join(RES, "scaling.csv"), index=False, float_format="%.4g")

    # Bellek modeli: tepe RSS (bayt) = taban + eğim·N  (en küçük kareler)
    mm = []
    for cfg in main_cfgs:
        r = np.array([m(cfg, n, "peak_rss_mb_mean") for n in sizes]) * 2 ** 20
        b, a = np.polyfit(np.array(sizes, dtype=float), r, 1)
        pred = a + b * np.array(sizes)
        r2 = 1 - np.sum((r - pred) ** 2) / np.sum((r - r.mean()) ** 2)
        mm.append({"config": cfg, "bytes_per_point_slope": b, "baseline_mb": a / 2 ** 20, "r2": r2,
                   "peak_rss_mb_500k": r[-1] / 2 ** 20})
    pd.DataFrame(mm).to_csv(os.path.join(RES, "memory_model.csv"), index=False, float_format="%.5g")

    # tracemalloc
    tm = pd.read_csv(os.path.join(RES, "trace_mem.csv"))
    tms = tm.groupby(["variant", "n"]).agg(bytes_per_point_mean=("bytes_per_point", "mean"),
                                           bytes_per_point_std=("bytes_per_point", "std"),
                                           traced_mb_mean=("traced_current_bytes", lambda s: s.mean() / 2 ** 20),
                                           traced_peak_mb_mean=("traced_peak_bytes", lambda s: s.mean() / 2 ** 20),
                                           reps=("rep", "count")).reset_index()
    tms.to_csv(os.path.join(RES, "trace_mem_summary.csv"), index=False, float_format="%.4g")

    # Derleme süreleri
    ct = pd.read_csv(os.path.join(RES, "compile_times.csv"))
    cts = ct.groupby(["lang", "step"], sort=False).agg(wall_s_mean=("wall_s", "mean"), wall_s_std=("wall_s", "std"),
                                                       cpu_s_mean=("user_s", lambda s: s.mean()),
                                                       reps=("rep", "count")).reset_index()
    sys_mean = ct.groupby(["lang", "step"], sort=False)["sys_s"].mean().values
    cts["cpu_s_mean"] = cts["cpu_s_mean"] + sys_mean
    cts.to_csv(os.path.join(RES, "compile_summary.csv"), index=False, float_format="%.4g")

    # Sanal çağrı deneyi
    ds = []
    for n in sizes:
        row = {"n": n}
        for opt in ["O2", "O0"]:
            v = m(f"cpp_{opt}", n)
            t = m(f"cpp_{opt}_template", n, exp="dispatch")
            d = m(f"cpp_{opt}_direct", n, exp="dispatch")
            row.update({f"cpp_{opt}_virtual": v, f"cpp_{opt}_template": t, f"cpp_{opt}_direct": d,
                        f"cpp_{opt}_virtual_over_template": v / t, f"cpp_{opt}_virtual_over_direct": v / d,
                        f"cpp_{opt}_virtual_std": m(f"cpp_{opt}", n, "fit_s_std"),
                        f"cpp_{opt}_template_std": m(f"cpp_{opt}_template", n, "fit_s_std", exp="dispatch"),
                        f"cpp_{opt}_direct_std": m(f"cpp_{opt}_direct", n, "fit_s_std", exp="dispatch")})
        po, pi = m("py_oop", n), m("py_inline", n, exp="dispatch")
        row.update({"py_method": po, "py_inline": pi, "py_method_over_inline": po / pi,
                    "py_method_std": m("py_oop", n, "fit_s_std"),
                    "py_inline_std": m("py_inline", n, "fit_s_std", exp="dispatch")})
        ds.append(row)
    pd.DataFrame(ds).to_csv(os.path.join(RES, "dispatch_summary.csv"), index=False, float_format="%.5g")

    # Manhattan
    mh = []
    for n in sizes:
        for cfg, exp_e in [("cpp_O2", "main"), ("cpp_O2_template", "dispatch"), ("py_oop", "main"), ("py_numpy", "main")]:
            e = m(cfg, n, exp=exp_e)
            h = m(cfg, n, exp="manhattan", metric="manhattan")
            mh.append({"n": n, "config": cfg, "euclidean_fit_s": e, "manhattan_fit_s": h,
                       "manhattan_std": m(cfg, n, "fit_s_std", exp="manhattan", metric="manhattan"),
                       "manhattan_over_euclidean": h / e})
    pd.DataFrame(mh).to_csv(os.path.join(RES, "manhattan_summary.csv"), index=False, float_format="%.5g")
    print("özet dosyaları yazıldı:", RES)


if __name__ == "__main__":
    main()

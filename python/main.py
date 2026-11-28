#!/usr/bin/env python3
"""main.py — komut satırı programı: veriyi okur, K-Means çalıştırır, sonuçları JSON olarak yazar.

Kullanım:
  python main.py --data ../data/points_10000.csv [--variant oop|slots|inline|numpy]
                 [--metric euclidean|manhattan] [--k 8] [--iters 20] [--seed 42] [--trace-mem]

Varyantlar:
  oop    : saf Python, Point sınıfı (öznitelikler __dict__ tabanlı), sanal-benzeri metot çağrısı
  slots  : saf Python, PointSlots (__slots__) sınıfı
  inline : saf Python, mesafe formülü döngüye gömülü (metot çağrısı maliyeti deneyi)
  numpy  : NumPy ile vektörleştirilmiş sürüm

--trace-mem: yalnızca veri yüklemesinin tracemalloc ile ölçülen bellek kullanımını raporlar
             (tracemalloc programı yavaşlattığı için süre ölçümlerinde KULLANILMAZ).
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def parse_args():
    ap = argparse.ArgumentParser(description="K-Means (Python)")
    ap.add_argument("--data", required=True)
    ap.add_argument("--variant", default="oop", choices=["oop", "slots", "inline", "numpy"])
    ap.add_argument("--metric", default="euclidean", choices=["euclidean", "manhattan"])
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--iters", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--trace-mem", action="store_true")
    return ap.parse_args()


def load(args):
    if args.variant == "numpy":
        from kmeans_py.data_io import load_array
        return load_array(args.data)
    from kmeans_py.data_io import load_points
    from kmeans_py.point import Point, PointSlots
    return load_points(args.data, PointSlots if args.variant == "slots" else Point)


def build_model(args):
    if args.variant == "numpy":
        from kmeans_py.kmeans_numpy import KMeansNumPy, make_metric_np
        return KMeansNumPy(args.k, args.iters, make_metric_np(args.metric), args.seed)
    from kmeans_py.distance import make_metric
    from kmeans_py.kmeans import KMeans
    from kmeans_py.kmeans_inlined import KMeansInlined
    if args.variant == "inline":
        if args.metric != "euclidean":
            raise SystemExit("inline yalnızca euclidean destekler")
        return KMeansInlined(args.k, args.iters, make_metric(args.metric), args.seed)
    return KMeans(args.k, args.iters, make_metric(args.metric), args.seed)


def trace_memory(args):
    """Veri yapısının (nokta listesi / dizi) bellekte kapladığı yeri tracemalloc ile ölçer."""
    import tracemalloc

    if args.variant == "numpy":
        import numpy  # noqa: F401  (içe aktarma maliyeti ölçüme karışmasın)
    from kmeans_py import data_io, point  # noqa: F401

    tracemalloc.start()
    data = load(args)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    n = len(data)
    out = {
        "lang": "python", "variant": args.variant, "n": n, "mode": "trace_mem",
        "traced_current_bytes": current, "traced_peak_bytes": peak,
        "bytes_per_point": current / n,
    }
    print(json.dumps(out))


def main():
    from kmeans_py.resource_usage import peak_rss_bytes

    args = parse_args()
    if args.trace_mem:
        trace_memory(args)
        return

    if args.variant == "numpy":
        import numpy  # noqa: F401  (NumPy'nin yüklenme süresi okuma süresine karışmasın)

    # 1) Dosya okuma süresi (ayrı ölçülür)
    t0 = time.perf_counter()
    data = load(args)
    t1 = time.perf_counter()

    # 2) Kümeleme (fit) süresi
    model = build_model(args)
    t2 = time.perf_counter()
    model.fit(data)
    t3 = time.perf_counter()

    out = {
        "lang": "python",
        "variant": args.variant,
        "n": len(data),
        "k": args.k,
        "iterations": args.iters,
        "metric": args.metric,
        "read_s": t1 - t0,
        "fit_s": t3 - t2,
        "inertia": model.inertia_,
        "centroids": [list(c) for c in model.centroids()],
        "cluster_sizes": model.cluster_sizes(),
        "python_version": sys.version.split()[0],
        "peak_rss_bytes": peak_rss_bytes(),
    }
    print(json.dumps(out))


if __name__ == "__main__":
    main()

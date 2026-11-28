#!/usr/bin/env python3
"""
Sentetik veri üretimi (bir kez çalıştırılır, iki dil de aynı CSV dosyalarını okur).

- Sabit tohum (seed) ile 8 adet 2 boyutlu Gauss kümesinden oluşan bir karışım üretilir.
- Önce en büyük boyut (500.000 nokta) üretilir; her nokta bileşeni rastgele seçildiği için
  ilk N satır da aynı dağılımdan bağımsız bir örneklemdir. Böylece küçük veri setleri
  büyüğün ön ekidir (10.000 ⊂ 50.000 ⊂ 100.000 ⊂ 500.000).
- Sayılar CSV'ye 6 ondalık basamakla yazılır. C++ (strtod) ve Python (float) aynı ondalık
  metni aynı IEEE-754 double değerine çevirir; bu nedenle iki dil bit düzeyinde aynı veriyi görür.
"""
import argparse
import json
import os

import numpy as np

DEFAULT_SIZES = [10_000, 50_000, 100_000, 500_000]
SEED = 2026
N_COMPONENTS = 8


def generate(max_n: int, seed: int = SEED):
    rng = np.random.default_rng(seed)
    # 8 küme merkezi [-60, 60] karesinde, standart sapmalar 3..7 arasında
    centers = rng.uniform(-60.0, 60.0, size=(N_COMPONENTS, 2))
    stds = rng.uniform(3.0, 7.0, size=N_COMPONENTS)
    labels = rng.integers(0, N_COMPONENTS, size=max_n)
    noise = rng.standard_normal(size=(max_n, 2))
    points = centers[labels] + noise * stds[labels, None]
    return points, centers, stds


def main():
    ap = argparse.ArgumentParser(description="K-Means deneyi için sentetik veri üretir")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "data"))
    ap.add_argument("--sizes", type=int, nargs="+", default=DEFAULT_SIZES)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    max_n = max(args.sizes)
    points, centers, stds = generate(max_n, args.seed)

    # Satırları bir kez metne çevir, her N için ilk N satırı yaz
    lines = [f"{x:.6f},{y:.6f}\n" for x, y in points]
    for n in sorted(args.sizes):
        path = os.path.join(args.out, f"points_{n}.csv")
        with open(path, "w", encoding="ascii", newline="\n") as f:
            f.write("x,y\n")
            f.writelines(lines[:n])
        print(f"yazıldı: {path} ({n} nokta, {os.path.getsize(path)/1e6:.1f} MB)")

    meta = {
        "seed": args.seed,
        "n_components": N_COMPONENTS,
        "true_centers": centers.tolist(),
        "true_stds": stds.tolist(),
        "sizes": sorted(args.sizes),
        "format": "x,y başlıklı CSV, 6 ondalık basamak",
    }
    with open(os.path.join(args.out, "data_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()

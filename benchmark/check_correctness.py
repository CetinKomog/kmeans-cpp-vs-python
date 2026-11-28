#!/usr/bin/env python3
"""check_correctness.py — tüm varyantların aynı veride aynı sonucu verdiğini doğrular.

Referans: C++ -O2 sanal çağrılı sürüm (aynı metrik, aynı N). Her çalıştırma için:
  - merkezler arasındaki en büyük mutlak fark,
  - inertia (toplam hata) bağıl farkı,
  - küme boyutlarının (her kümedeki nokta sayısı) birebir aynı olup olmadığı.
Çıktı: results/correctness.csv  (çalışma başarısızsa çıkış kodu 1)
"""
import csv
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TOL_CENTROID = 1e-9   # mutlak (koordinatlar ~±60 aralığında)
TOL_INERTIA = 1e-12   # bağıl


def main():
    res_dir = sys.argv[sys.argv.index("--dir") + 1] if "--dir" in sys.argv else os.path.join(ROOT, "results")
    runs = [json.loads(l) for l in open(os.path.join(res_dir, "runs.jsonl"), encoding="utf-8")]
    ref = {}
    for r in runs:
        if r["config"] == "cpp_O2" and r["rep"] == 1:
            ref[(r["metric"], r["n"])] = r

    rows, all_ok = [], True
    for r in runs:
        base = ref[(r["metric"], r["n"])]
        dc = max(abs(a - b) for ca, cb in zip(r["centroids"], base["centroids"]) for a, b in zip(ca, cb))
        di = abs(r["inertia"] - base["inertia"]) / abs(base["inertia"])
        same_sizes = r["cluster_sizes"] == base["cluster_sizes"]
        ok = dc <= TOL_CENTROID and di <= TOL_INERTIA and same_sizes
        all_ok &= ok
        rows.append({"experiment": r["experiment"], "config": r["config"], "metric": r["metric"], "n": r["n"],
                     "rep": r["rep"], "max_abs_centroid_diff": f"{dc:.3e}", "inertia_rel_diff": f"{di:.3e}",
                     "bit_identical_centroids": dc == 0.0, "same_cluster_sizes": same_sizes, "ok": ok})

    path = os.path.join(res_dir, "correctness.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # Özet
    seen = {}
    for row in rows:
        key = (row["config"], row["metric"])
        s = seen.setdefault(key, {"max_dc": 0.0, "max_di": 0.0, "bit": True, "ok": True})
        s["max_dc"] = max(s["max_dc"], float(row["max_abs_centroid_diff"]))
        s["max_di"] = max(s["max_di"], float(row["inertia_rel_diff"]))
        s["bit"] &= row["bit_identical_centroids"]
        s["ok"] &= row["ok"]
    print(f"{'yapılandırma':<18}{'metrik':<11}{'maks merkez farkı':>18}{'maks inertia bağıl fark':>25}  bit-aynı  durum")
    for (cfg, met), s in seen.items():
        print(f"{cfg:<18}{met:<11}{s['max_dc']:>18.2e}{s['max_di']:>25.2e}  {str(s['bit']):<8}  {'OK' if s['ok'] else 'HATA'}")
    print("TÜM KONTROLLER BAŞARILI" if all_ok else "UYARI: tolerans dışı sonuç var!")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()

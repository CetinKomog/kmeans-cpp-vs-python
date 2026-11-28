#!/usr/bin/env python3
"""count_loc.py — kaynak kod satırı sayısı (boş satırlar, yorumlar ve docstring'ler hariç).

Gruplar: core  = sınıflar (Point, DistanceMetric ve türevleri, Cluster, LCG, KMeans, veri okuma)
         main  = komut satırı programı (argüman işleme, zaman ölçümü, JSON çıktı)
         extra = yalnızca ek deneylerde kullanılan kod (sanal çağrı varyantları, NumPy sürümü)
Çıktı: results/loc.csv
"""
import csv
import io
import os
import re
import tokenize

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

CPP_CORE = ["include/Point.hpp", "include/DistanceMetric.hpp", "include/Cluster.hpp", "include/Lcg.hpp",
            "include/KMeans.hpp", "src/KMeans.cpp", "include/DataLoader.hpp", "src/DataLoader.cpp"]
CPP_MAIN = ["src/main.cpp"]
CPP_EXTRA = ["include/DispatchVariants.hpp"]
PY_CORE = ["kmeans_py/point.py", "kmeans_py/distance.py", "kmeans_py/cluster.py", "kmeans_py/lcg.py",
           "kmeans_py/kmeans.py", "kmeans_py/data_io.py", "kmeans_py/__init__.py"]
PY_MAIN = ["main.py"]
PY_EXTRA = ["kmeans_py/kmeans_inlined.py", "kmeans_py/kmeans_numpy.py"]


def cpp_sloc(path):
    text = open(path, encoding="utf-8").read()
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)  # blok yorumlar
    n = 0
    for line in text.splitlines():
        line = re.sub(r"//.*", "", line).strip()
        if line:
            n += 1
    return n


def py_sloc(path):
    src = open(path, encoding="utf-8").read()
    code_lines = set()
    prev_type = tokenize.INDENT
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.STRING and prev_type in (tokenize.INDENT, tokenize.NEWLINE, tokenize.DEDENT):
            prev_type = tok.type  # docstring: sayma
            continue
        if tok.type not in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
                            tokenize.DEDENT, tokenize.ENDMARKER):
            for ln in range(tok.start[0], tok.end[0] + 1):
                code_lines.add(ln)
        if tok.type not in (tokenize.COMMENT, tokenize.NL):
            prev_type = tok.type
    return len(code_lines)


def main():
    rows = []
    groups = [("cpp_core", CPP_CORE, "cpp", cpp_sloc), ("cpp_main", CPP_MAIN, "cpp", cpp_sloc),
              ("cpp_extra", CPP_EXTRA, "cpp", cpp_sloc), ("py_core", PY_CORE, "python", py_sloc),
              ("py_main", PY_MAIN, "python", py_sloc), ("py_extra", PY_EXTRA, "python", py_sloc)]
    for group, files, base, fn in groups:
        for f in files:
            p = os.path.join(ROOT, base, f)
            total = sum(1 for _ in open(p, encoding="utf-8"))
            rows.append((group, f, fn(p), total))
    path = os.path.join(ROOT, "results", "loc.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["group", "file", "sloc", "total_lines"])
        w.writerows(rows)
    for g in [g[0] for g in groups]:
        s = sum(r[2] for r in rows if r[0] == g)
        t = sum(r[3] for r in rows if r[0] == g)
        print(f"{g:>9}: {s} kod satırı ({t} toplam satır)")


if __name__ == "__main__":
    main()

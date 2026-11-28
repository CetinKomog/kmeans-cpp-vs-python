#!/usr/bin/env python3
"""make_figures.py — özet tablolardan Türkçe etiketli PNG grafikler üretir (results/figures/).

Renkler sabit sırayla atanır ve her varlık tüm grafiklerde aynı rengi taşır
(C++ -O2 mavi, saf Python turuncu, NumPy turkuaz, C++ -O0 sarı, __slots__ pembe).
Renk tek başına bilgi taşımaz: her seride ayrı işaretçi (marker) şekli ve lejant vardır;
sayısal değerler rapordaki tablolarda da verilir.
"""
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")
sys.path.insert(0, os.path.join(ROOT, "python"))

TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
STYLE = {  # yapılandırma → (etiket, renk, işaretçi)
    "cpp_O2": ("C++ (-O2)", "#257de0", "o"),
    "py_oop": ("Python (saf, Point)", "#f47230", "s"),
    "py_numpy": ("Python + NumPy", "#00b894", "^"),
    "cpp_O0": ("C++ (-O0)", "#f2a600", "D"),
    "py_slots": ("Python (saf, __slots__)", "#ee7fac", "v"),
}
EXTRA = {"template": "#008a17", "direct": "#6a4ce2", "inline": "#008a17"}
MAIN = ["cpp_O2", "cpp_O0", "py_oop", "py_slots", "py_numpy"]

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": "#bdbdbd", "axes.labelcolor": TEXT,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "text.color": TEXT, "axes.titlesize": 11,
    "axes.titleweight": "bold", "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "legend.frameon": False,
    "figure.dpi": 100, "savefig.dpi": 200, "savefig.bbox": "tight", "lines.linewidth": 2,
})


def tr_num(x, _=None):
    """Türkçe sayı biçimi: binlik ayırıcı nokta."""
    if x >= 1000:
        return f"{int(x):,}".replace(",", ".")
    return f"{x:g}".replace(".", ",")


def tr_float(x, nd=2):
    return f"{x:.{nd}f}".replace(".", ",")


def save(fig, name):
    path = os.path.join(FIG, name)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    print("yazıldı:", path)


def bar_ends(ax, bars):
    """Çubuk uçlarını hafifçe yuvarlatılmış gösterme yerine ince kenar boşluğu bırak (2px yüzey aralığı)."""
    for b in bars:
        b.set_edgecolor("white")
        b.set_linewidth(1.0)


def main():
    os.makedirs(FIG, exist_ok=True)
    s = pd.read_csv(os.path.join(RES, "summary.csv"))
    main_s = s[(s.experiment == "main")]
    sizes = sorted(main_s.n.unique())

    def series(cfg, col, exp="main", metric="euclidean"):
        d = s[(s.experiment == exp) & (s.config == cfg) & (s.metric == metric)].sort_values("n")
        return d.n.values, d[f"{col}_mean"].values, d[f"{col}_std"].values

    # 1) Süre vs N — (a) doğrusal (b) logaritmik y ekseni
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for ax, logy in zip(axes, [False, True]):
        for cfg in MAIN:
            lab, col, mk = STYLE[cfg]
            x, y, e = series(cfg, "fit_s")
            ax.errorbar(x, y, yerr=e, label=lab, color=col, marker=mk, markersize=6, capsize=3,
                        markeredgecolor="white", markeredgewidth=0.8)
        ax.set_xlabel("Nokta sayısı (N)")
        ax.set_ylabel("Kümeleme (fit) süresi [s]")
        ax.xaxis.set_major_formatter(FuncFormatter(tr_num))
        if logy:
            ax.set_yscale("log")
            ax.set_title("(b) Logaritmik y ekseni")
        else:
            ax.set_title("(a) Doğrusal eksenler")
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: tr_float(v, 0) if v == int(v) else tr_float(v, 1)))
    axes[0].legend(loc="upper left")
    fig.suptitle("K-Means kümeleme süresi (K=8, 20 iterasyon, Öklid; 3 tekrar ortalaması ± std)", fontsize=11)
    save(fig, "sure_vs_N.png")

    # 2) Log-log ölçeklenebilirlik
    sc = pd.read_csv(os.path.join(RES, "scaling.csv")).set_index("config")
    fig, ax = plt.subplots(figsize=(7.5, 5))
    for cfg in MAIN:
        lab, col, mk = STYLE[cfg]
        x, y, _ = series(cfg, "fit_s")
        ax.plot(x, y, color=col, marker=mk, markersize=6, markeredgecolor="white",
                label=f"{lab}  — eğim {tr_float(sc.loc[cfg, 'loglog_slope_fit_time'])}")
    xr = np.array([sizes[0], sizes[-1]], dtype=float)
    y0 = series("cpp_O2", "fit_s")[1][0] / 3
    ax.plot(xr, y0 * xr / xr[0], color=TEXT2, linestyle="--", linewidth=1.2, label="Referans: eğim 1 (O(N))")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Nokta sayısı (N) — log ölçek")
    ax.set_ylabel("Kümeleme süresi [s] — log ölçek")
    ax.xaxis.set_major_formatter(FuncFormatter(tr_num))
    ax.set_title("Ölçeklenebilirlik (log-log): eğim ≈ 1 → süre N ile doğrusal artar")
    ax.legend(loc="upper left", fontsize=9)
    save(fig, "loglog_olceklenebilirlik.png")

    # 3) Bellek vs N  (-O0 ve -O2 aynı belleği kullandığı için çizgiler üst üste biner; -O0 kesikli)
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    for cfg in MAIN:
        lab, col, mk = STYLE[cfg]
        x, y, e = series(cfg, "peak_rss_mb")
        if cfg == "cpp_O0":
            lab += " — -O2 ile üst üste"
        ax.errorbar(x, y, yerr=e, label=lab, color=col, marker=mk, markersize=6 if cfg != "cpp_O0" else 4,
                    capsize=3, markeredgecolor="white", markeredgewidth=0.8,
                    linestyle="--" if cfg == "cpp_O0" else "-", zorder=3 if cfg == "cpp_O0" else 2)
    ax.set_xlabel("Nokta sayısı (N)")
    ax.set_ylabel("Tepe bellek (peak RSS) [MB]")
    ax.xaxis.set_major_formatter(FuncFormatter(tr_num))
    ax.set_title("Süreç başına tepe bellek kullanımı")
    ax.legend(loc="upper left")
    save(fig, "bellek_vs_N.png")

    # 4) Hızlanma oranları
    sp = pd.read_csv(os.path.join(RES, "speedup.csv"))
    pairs = [("py_oop_over_cpp_O2", "Saf Python / C++ (-O2)", "#f47230"),
             ("py_oop_over_py_numpy", "Saf Python / NumPy", "#00b894"),
             ("py_numpy_over_cpp_O2", "NumPy / C++ (-O2)", "#257de0")]
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    w = 0.26
    xi = np.arange(len(sp))
    for i, (colname, lab, col) in enumerate(pairs):
        bars = ax.bar(xi + (i - 1) * w, sp[colname], width=w, color=col, label=lab)
        bar_ends(ax, bars)
        for b, v in zip(bars, sp[colname]):
            ax.text(b.get_x() + b.get_width() / 2, v, f"{tr_float(v, 1)}×", ha="center", va="bottom", fontsize=8,
                    color=TEXT)
    ax.set_xticks(xi)
    ax.set_xticklabels([tr_num(n) for n in sp.n])
    ax.set_xlabel("Nokta sayısı (N)")
    ax.set_ylabel("Süre oranı (kaç kat yavaş)")
    ax.set_title("Kümeleme süresi oranları (büyük süre / küçük süre)")
    ax.set_ylim(0, max(sp[c].max() for c, _, _ in pairs) * 1.35)
    ax.legend(loc="upper center", ncol=3, fontsize=9)
    ax.grid(axis="x", visible=False)
    save(fig, "hizlanma_oranlari.png")

    # 5) Nokta başına bellek
    tm = pd.read_csv(os.path.join(RES, "trace_mem_summary.csv"))
    mm = pd.read_csv(os.path.join(RES, "memory_model.csv")).set_index("config")
    nmax = sizes[-1]
    tmv = {v: float(tm[(tm.variant == v) & (tm.n == nmax)].bytes_per_point_mean.iloc[0]) for v in ["oop", "slots", "numpy"]}
    runs = [json.loads(l) for l in open(os.path.join(RES, "runs.jsonl"), encoding="utf-8")]
    sizeof_point = next(r["sizeof_point"] for r in runs if r["lang"] == "cpp")
    rows = [("C++ std::vector<Point>", sizeof_point, mm.loc["cpp_O2", "bytes_per_point_slope"], "cpp_O2"),
            ("Python + NumPy (N×2 dizi)", tmv["numpy"], mm.loc["py_numpy", "bytes_per_point_slope"], "py_numpy"),
            ("Python Point (__slots__)", tmv["slots"], mm.loc["py_slots", "bytes_per_point_slope"], "py_slots"),
            ("Python Point (normal)", tmv["oop"], mm.loc["py_oop", "bytes_per_point_slope"], "py_oop")]
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    yi = np.arange(len(rows))
    h = 0.36
    b1 = ax.barh(yi + h / 2, [r[1] for r in rows], height=h, color="#257de0", label="Veri yapısı (sizeof / tracemalloc)")
    b2 = ax.barh(yi - h / 2, [r[2] for r in rows], height=h, color="#f2a600", label="Tepe bellek eğimi (RSS, N'ye göre)")
    bar_ends(ax, b1)
    bar_ends(ax, b2)
    for bars in (b1, b2):
        for b in bars:
            ax.text(b.get_width(), b.get_y() + b.get_height() / 2, f" {tr_float(b.get_width(), 1)} B", va="center",
                    fontsize=8.5, color=TEXT)
    ax.set_yticks(yi)
    ax.set_yticklabels([r[0] for r in rows])
    ax.set_xlabel("Nokta başına bellek [bayt]")
    ax.set_title(f"Nokta başına bellek (N = {tr_num(nmax)})")
    ax.legend(loc="lower right", fontsize=9)
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, max(max(r[1], r[2]) for r in rows) * 1.18)
    save(fig, "nokta_basina_bellek.png")

    # 6) Sanal çağrı maliyeti
    ds = pd.read_csv(os.path.join(RES, "dispatch_summary.csv")).set_index("n")
    d = ds.loc[nmax]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3), gridspec_kw={"width_ratios": [2, 1]})
    ax = axes[0]
    kinds = [("virtual", "Sanal çağrı (virtual)", "#257de0"), ("template", "Şablon (template)", EXTRA["template"]),
             ("direct", "Doğrudan formül", EXTRA["direct"])]
    xi = np.arange(2)
    for i, (k, lab, col) in enumerate(kinds):
        vals = [d[f"cpp_O2_{k}"], d[f"cpp_O0_{k}"]]
        errs = [d[f"cpp_O2_{k}_std"], d[f"cpp_O0_{k}_std"]]
        bars = ax.bar(xi + (i - 1) * 0.26, vals, yerr=errs, capsize=3, width=0.26, color=col, label=lab)
        bar_ends(ax, bars)
        for b, v, e in zip(bars, vals, errs):
            ax.text(b.get_x() + b.get_width() / 2, v + e, f"{tr_float(v, 3)}", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(xi)
    ax.set_xticklabels(["g++ -O2", "g++ -O0"])
    ax.set_ylabel("Kümeleme süresi [s]")
    ax.set_title(f"(a) C++: mesafe çağrısının biçimi (N = {tr_num(nmax)})")
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(axis="x", visible=False)
    ax = axes[1]
    vals = [d["py_method"], d["py_inline"]]
    errs = [d["py_method_std"], d["py_inline_std"]]
    bars = ax.bar([0, 1], vals, yerr=errs, capsize=3, width=0.5, color=["#f47230", EXTRA["inline"]])
    bar_ends(ax, bars)
    for b, v, e in zip(bars, vals, errs):
        ax.text(b.get_x() + b.get_width() / 2, v + e, f"{tr_float(v, 2)}", ha="center", va="bottom", fontsize=8)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["Metot çağrısı\n(metric.distance)", "Formül döngüde\n(çağrı yok)"])
    ax.set_ylabel("Kümeleme süresi [s]")
    ax.set_title(f"(b) Saf Python (N = {tr_num(nmax)})")
    ax.grid(axis="x", visible=False)
    save(fig, "sanal_cagri_maliyeti.png")

    # 7) Manhattan vs Öklid
    mh = pd.read_csv(os.path.join(RES, "manhattan_summary.csv"))
    mh = mh[mh.n == nmax].set_index("config")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, cfgs, title in [(axes[0], ["cpp_O2", "cpp_O2_template"], "(a) C++ (-O2)"),
                            (axes[1], ["py_oop", "py_numpy"], "(b) Python")]:
        xi = np.arange(len(cfgs))
        for i, (colname, lab, col) in enumerate([("euclidean_fit_s", "Öklid", "#257de0"),
                                                 ("manhattan_fit_s", "Manhattan", "#f47230")]):
            vals = [mh.loc[c, colname] for c in cfgs]
            bars = ax.bar(xi + (i - 0.5) * 0.34, vals, width=0.34, color=col, label=lab)
            bar_ends(ax, bars)
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, v, tr_float(v, 3 if v < 1 else 2), ha="center", va="bottom",
                        fontsize=8)
        names = {"cpp_O2": "Sanal çağrı", "cpp_O2_template": "Şablon", "py_oop": "Saf Python", "py_numpy": "NumPy"}
        ax.set_xticks(xi)
        ax.set_xticklabels([names[c] for c in cfgs])
        ax.set_ylabel("Kümeleme süresi [s]")
        ax.set_title(title)
        ax.grid(axis="x", visible=False)
        ax.set_ylim(0, max(max(mh.loc[c, "euclidean_fit_s"], mh.loc[c, "manhattan_fit_s"]) for c in cfgs) * 1.3)
        ax.legend(loc="upper center", ncol=2, fontsize=9)
    fig.suptitle(f"Mesafe metriğinin etkisi (N = {tr_num(nmax)})", fontsize=11)
    save(fig, "manhattan_oklid.png")

    # 8) Derleme / başlatma süreleri
    cs = pd.read_csv(os.path.join(RES, "compile_summary.csv"))
    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    labels = [("cpp", "g++ -O0 derleme", "C++: g++ -O0 ile derleme", "#f2a600"),
              ("cpp", "g++ -O2 derleme", "C++: g++ -O2 ile derleme", "#257de0"),
              ("python", "yorumlayıcı başlatma", "Python: yorumlayıcı başlatma", "#f47230"),
              ("python", "bytecode derleme (compileall -f)", "Python: bytecode derleme", "#f47230"),
              ("python", "paket import (kmeans_py)", "Python: başlat + kmeans_py import", "#f47230"),
              ("python", "NumPy import", "Python: başlat + NumPy import", "#00b894")]
    vals, errs, names, cols = [], [], [], []
    for lang, step, nm, col in labels:
        r = cs[(cs.lang == lang) & (cs.step == step)].iloc[0]
        vals.append(r.wall_s_mean)
        errs.append(r.wall_s_std)
        names.append(nm)
        cols.append(col)
    yi = np.arange(len(vals))[::-1]
    bars = ax.barh(yi, vals, xerr=errs, capsize=3, color=cols, height=0.6)
    bar_ends(ax, bars)
    for b, v, e in zip(bars, vals, errs):
        ax.text(v + e, b.get_y() + b.get_height() / 2, f"  {tr_float(v, 3)} s", va="center", fontsize=8.5)
    ax.set_yticks(yi)
    ax.set_yticklabels(names)
    ax.set_xlabel("Süre [s] (3 tekrar ortalaması)")
    ax.set_title("Derleme ve başlatma süreleri")
    ax.set_xlim(0, max(vals) * 1.25)
    ax.grid(axis="y", visible=False)
    save(fig, "derleme_sureleri.png")

    # 9) Dosya okuma süresi
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    for cfg in ["cpp_O2", "py_oop", "py_slots", "py_numpy"]:
        lab, col, mk = STYLE[cfg]
        x, y, e = series(cfg, "read_s")
        ax.errorbar(x, y, yerr=e, label=lab, color=col, marker=mk, markersize=6, capsize=3,
                    markeredgecolor="white", markeredgewidth=0.8)
    ax.set_xlabel("Nokta sayısı (N)")
    ax.set_ylabel("CSV okuma süresi [s]")
    ax.xaxis.set_major_formatter(FuncFormatter(tr_num))
    ax.set_title("Veri dosyasını okuma ve nesneleri oluşturma süresi")
    ax.legend(loc="upper left")
    save(fig, "okuma_suresi.png")

    # 10) CPU kullanımı (N maks)
    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    cpu_rows = []
    for cfg in MAIN:
        r = s[(s.experiment == "main") & (s.config == cfg) & (s.n == nmax)].iloc[0]
        cpu_rows.append((STYLE[cfg][0], r.user_s_mean, r.sys_s_mean, r.wall_s_mean))
    yi = np.arange(len(cpu_rows))[::-1]
    b1 = ax.barh(yi, [c[1] for c in cpu_rows], height=0.55, color="#257de0", label="Kullanıcı (user) CPU")
    b2 = ax.barh(yi, [c[2] for c in cpu_rows], left=[c[1] for c in cpu_rows], height=0.55, color="#f47230",
                 label="Çekirdek (sys) CPU")
    bar_ends(ax, b1)
    bar_ends(ax, b2)
    for y, c in zip(yi, cpu_rows):
        ax.text(c[1] + c[2], y, f"  {tr_float(c[1] + c[2], 2)} s (duvar: {tr_float(c[3], 2)} s)", va="center", fontsize=8.5)
    ax.set_yticks(yi)
    ax.set_yticklabels([c[0] for c in cpu_rows])
    ax.set_xlabel("CPU süresi [s]")
    ax.set_title(f"Sürecin tamamı için CPU süresi (N = {tr_num(nmax)})")
    ax.legend(loc="lower right", fontsize=9)
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, max(c[1] + c[2] for c in cpu_rows) * 1.45)
    save(fig, "cpu_kullanimi.png")

    # 11) Kümeleme sonucu (görsel doğrulama) — 10.000 nokta
    from kmeans_py.data_io import load_array
    from kmeans_py.lcg import choose_initial_indices

    X = load_array(os.path.join(ROOT, "data", f"points_{sizes[0]}.csv"))
    meta = json.load(open(os.path.join(ROOT, "data", "data_meta.json"), encoding="utf-8"))
    init = X[choose_initial_indices(len(X), 8, 42)]
    cpp = next(r for r in runs if r["config"] == "cpp_O2" and r["n"] == sizes[0] and r["metric"] == "euclidean")
    py = next(r for r in runs if r["config"] == "py_oop" and r["n"] == sizes[0] and r["metric"] == "euclidean")
    fc = np.array(cpp["centroids"])
    fp = np.array(py["centroids"])
    fig, ax = plt.subplots(figsize=(6.6, 6))
    ax.scatter(X[:, 0], X[:, 1], s=3, color="#bdbdbd", alpha=0.6, linewidths=0, label=f"Veri ({tr_num(len(X))} nokta)")
    ax.scatter(init[:, 0], init[:, 1], s=70, marker="X", color="#f47230", edgecolors="white", linewidths=0.8,
               label="Başlangıç merkezleri (LCG, tohum 42)", zorder=3)
    ax.scatter(fc[:, 0], fc[:, 1], s=90, marker="o", color="#257de0", edgecolors="white", linewidths=1.2,
               label="Final merkezler — C++", zorder=4)
    ax.scatter(fp[:, 0], fp[:, 1], s=22, marker="+", color="#191919", linewidths=1.4,
               label="Final merkezler — Python (aynı)", zorder=5)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.set_aspect("equal", adjustable="datalim")
    ax.set_title("Kümeleme sonucu: C++ ve Python aynı merkezleri buluyor")
    ax.legend(loc="lower left", fontsize=8.5, frameon=True, facecolor="white", edgecolor="#e6e6e6")
    _ = meta
    save(fig, "kumeleme_sonucu.png")


if __name__ == "__main__":
    main()

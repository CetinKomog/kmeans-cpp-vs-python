#!/usr/bin/env python3
"""build_report.py — ölçüm sonuçlarından (results/*.csv) Türkçe Word raporunu üretir.

Rapordaki TÜM sayılar results/ klasöründeki CSV/JSON dosyalarından okunur; elle yazılmış ölçüm değeri yoktur.
Ölçümler başka bir bilgisayarda yeniden çalıştırılırsa (run_all.py) bu script raporu yeni sayılarla yeniden üretir.
Grup bilgileri report/report_config.json dosyasından okunur.

İçindekiler sayfa numaraları için rapor LibreOffice ile PDF'e çevrilip başlıkların sayfaları bulunur
(soffice ve pdftotext yoksa içindekiler Word'de "Alanı güncelleştir" ile doldurulabilir).

Kullanım:  python report/build_report.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docx_helpers import Report, tr, tri  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")
RFIG = os.path.join(ROOT, "report", "figures")
OUT = os.path.join(ROOT, "report", "MTM4661_KMeans_CPP_Python_Rapor.docx")
K, ITERS = 8, 20


# ============================================================================ veri
def fs(x):
    """Saniye değerini okunur basamakla yaz."""
    if x < 1:
        return tr(x, 4)
    if x < 10:
        return tr(x, 3)
    return tr(x, 2)


def pm(m, s):
    return f"{fs(m)} ± {fs(s)}"


def pct(x, nd=0):
    return f"%{tr(x, nd)}"


def _sci(x):
    """1.6e-14 → '1,6×10⁻¹⁴' (Türkçe bilimsel gösterim)."""
    if x == 0:
        return "0"
    import math
    e = math.floor(math.log10(abs(x)))
    sup = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
    return f"{tr(x / 10 ** e, 1)}×10{str(e).translate(sup)}"


class Ctx:
    def __init__(self):
        j = lambda *p: json.load(open(os.path.join(*p), encoding="utf-8"))  # noqa: E731
        self.cfg = j(ROOT, "report", "report_config.json")
        self.sys = j(RES, "system_info.json")
        self.obj = j(RES, "object_sizes.json")
        self.meta = j(ROOT, "data", "data_meta.json")
        rd = lambda f: pd.read_csv(os.path.join(RES, f))  # noqa: E731
        self.s, self.raw, self.sp = rd("summary.csv"), rd("raw_results.csv"), rd("speedup.csv")
        self.sc, self.mm, self.tm = rd("scaling.csv").set_index("config"), rd("memory_model.csv").set_index("config"), rd("trace_mem_summary.csv")
        self.cs, self.ds, self.mh = rd("compile_summary.csv"), rd("dispatch_summary.csv").set_index("n"), rd("manhattan_summary.csv")
        self.loc, self.corr = rd("loc.csv"), rd("correctness.csv")
        self.runs = [json.loads(l) for l in open(os.path.join(RES, "runs.jsonl"), encoding="utf-8")]
        self.N = sorted(self.s.n.unique())
        self.NMIN, self.NMAX = self.N[0], self.N[-1]
        self.reps = int(self.raw.rep.max())

    def g(self, cfg, n, col="fit_s", stat="mean", exp="main", metric="euclidean"):
        r = self.s[(self.s.experiment == exp) & (self.s.config == cfg) & (self.s.n == n) & (self.s.metric == metric)]
        return float(r[f"{col}_{stat}"].iloc[0])

    def rng(self, col):
        return float(self.sp[col].min()), float(self.sp[col].max())

    def tmv(self, variant, n=None):
        n = n or self.NMAX
        return float(self.tm[(self.tm.variant == variant) & (self.tm.n == n)].bytes_per_point_mean.iloc[0])

    def cmp(self, lang, step, col="wall_s_mean"):
        return float(self.cs[(self.cs.lang == lang) & (self.cs.step == step)][col].iloc[0])

    def loc_sum(self, group, col="sloc"):
        return int(self.loc[self.loc.group == group][col].sum())


# ============================================================================ metin parçaları
CPP_ABS = """class DistanceMetric {
public:
    virtual ~DistanceMetric() = default;

    // saf sanal (pure virtual) fonksiyon
    virtual double distance(
        const Point& a, const Point& b) const = 0;

    virtual std::string name() const = 0;
};

// DistanceMetric m;   // DERLEME HATASI:
//   soyut sınıftan nesne üretilemez"""
PY_ABS = """from abc import ABC, abstractmethod

class DistanceMetric(ABC):
    @abstractmethod
    def distance(self, a, b) -> float:
        \"\"\"İki nokta arasındaki mesafe.\"\"\"

    @property
    @abstractmethod
    def name(self) -> str:
        \"\"\"Metriğin adı.\"\"\"

# m = DistanceMetric()  # ÇALIŞMA ZAMANI
#   HATASI: TypeError (nesne üretilirken)"""

CPP_INH = """class EuclideanDistance final
        : public DistanceMetric {
public:
    double distance(const Point& a,
                    const Point& b)
                    const override {
        const double dx = a.x - b.x;
        const double dy = a.y - b.y;
        return std::sqrt(dx * dx + dy * dy);
    }
    std::string name() const override {
        return "euclidean";
    }
};"""
PY_INH = """class EuclideanDistance(DistanceMetric):

    def distance(self, a, b) -> float:
        dx = a.x - b.x
        dy = a.y - b.y
        return sqrt(dx * dx + dy * dy)

    @property
    def name(self) -> str:
        return "euclidean"
"""

CPP_POLY = """void KMeans::assignStep(
        std::vector<Point>& points) {
  for (Cluster& c : clusters_) c.reset();
  for (Point& p : points) {
    std::size_t best = 0;
    double bestDist = metric_->distance(
        p, clusters_[0].centroid());
    for (std::size_t j = 1; j < k_; ++j) {
      // sanal çağrı (vtable üzerinden)
      const double d = metric_->distance(
          p, clusters_[j].centroid());
      if (d < bestDist) {
        bestDist = d;
        best = j;
      }
    }
    p.cluster = static_cast<int>(best);
    clusters_[best].add(p);
  }
}"""
PY_POLY = """def _assign_step(self, points):
    clusters = self.clusters
    metric = self.metric
    k = self.k
    for c in clusters:
        c.reset()
    for p in points:
        best = 0
        best_dist = metric.distance(
            p, clusters[0].centroid)
        for j in range(1, k):
            # dinamik metot çözümleme
            d = metric.distance(
                p, clusters[j].centroid)
            if d < best_dist:
                best_dist = d
                best = j
        p.cluster = best
        clusters[best].add(p)"""

CPP_MEM = """struct Point {         // sizeof(Point) == 24
    double x = 0.0;     // 8 bayt, nesnenin içinde
    double y = 0.0;     // 8 bayt
    int cluster = -1;   // 4 bayt (+4 hizalama)
    Point(double x_, double y_,
          int c = -1) noexcept
        : x(x_), y(y_), cluster(c) {}
};

// Noktalar vektörde BİTİŞİK (yan yana) durur
std::vector<Point> points = loadPointsCsv(path);

// Sahiplik: unique_ptr (RAII) — delete yazılmaz;
// model yok olunca metrik de otomatik silinir
KMeans model(8, 20,
    std::make_unique<EuclideanDistance>());
model.fit(points);"""
PY_MEM = """class Point:
    def __init__(self, x, y, cluster=-1):
        self.x = x        # ayrı bir float NESNESİ
        self.y = y        # ayrı bir float NESNESİ
        self.cluster = cluster

class PointSlots:     # __dict__ oluşturulmaz
    __slots__ = ("x", "y", "cluster")
    ...

# Liste yalnızca nesnelere işaretçi tutar;
# her Point heap'te ayrı bir nesnedir
points = load_points(path)

# Bellek: referans sayımı + çöp toplayıcı
model = KMeans(8, 20, EuclideanDistance())
model.fit(points)"""

CPP_VAL = """explicit Cluster(const Point& centroid) noexcept
    : centroid_(centroid.x, centroid.y) {}
// centroid_ bir DEĞERDİR: noktanın kopyasıdır.
// Merkez güncellenince veri noktası değişmez.

void updateCentroid() noexcept {
    if (count_ > 0) {
        const double n =
            static_cast<double>(count_);
        centroid_.x = sumX_ / n;
        centroid_.y = sumY_ / n;
    }
}"""
PY_VAL = """def __init__(self, centroid):
    # Python'da atama REFERANS kopyalar.
    # self._centroid = centroid yazsaydık merkez
    # güncellenirken veri noktası da değişirdi!
    self._centroid = type(centroid)(centroid.x,
                                    centroid.y)

def update_centroid(self):
    if self._count > 0:
        n = self._count
        self._centroid.x = self._sum_x / n
        self._centroid.y = self._sum_y / n"""

CPP_ENC = """class Cluster {
public:
    const Point& centroid() const noexcept {
        return centroid_;
    }
    std::size_t size() const noexcept {
        return count_;
    }
private:                 // erişim derleyici
    Point centroid_;     // tarafından denetlenir
    double sumX_ = 0.0, sumY_ = 0.0;
    std::size_t count_ = 0;
};
// c.count_ = 5;   → DERLEME HATASI"""
PY_ENC = """class Cluster:
    @property
    def centroid(self):
        return self._centroid

    @property
    def size(self) -> int:
        return self._count

# "_" ile başlayan adlar yalnızca GELENEK:
# c._count = 5   → çalışır (engellenmez)
# c.size = 5     → AttributeError
#                  (property'nin setter'ı yok)"""

CPP_TYPE = """// Tipler derleme zamanında denetlenir
KMeans m(8, 20, "euclidean");
//  → DERLEME HATASI: const char* →
//    unique_ptr<DistanceMetric> dönüşümü yok

Point p(1.0, 2.0);
p.x = "abc";   // → DERLEME HATASI"""
PY_TYPE = """# Tip ipuçları (-> float) çalışma anında
# denetlenmez; hata ancak kod çalışınca çıkar
KMeans(8, 20, "euclidean")
#  → TypeError (bizim isinstance kontrolümüz)

p = Point(1.0, 2.0)
p.x = "abc"    # kabul edilir!
# hata ancak distance() içinde a.x - b.x
# çalıştığında ortaya çıkar (TypeError)"""

NP_SNIPPET = """class EuclideanDistanceNP(VectorDistanceMetric):
    def pairwise(self, X, C):           # X: (N,2), C: (K,2)
        dx = X[:, 0:1] - C[:, 0]        # yayınlama → (N,K)
        dy = X[:, 1:2] - C[:, 1]
        return np.sqrt(dx * dx + dy * dy)

# KMeansNumPy.fit içindeki iterasyon döngüsü:
for _ in range(self.iterations):
    D = self.metric.pairwise(X, C)                 # atama: N×K matris
    labels = np.argmin(D, axis=1)
    counts = np.bincount(labels, minlength=k)
    sx = np.bincount(labels, weights=xs, minlength=k)   # güncelleme
    sy = np.bincount(labels, weights=ys, minlength=k)
    nonempty = counts > 0
    C[nonempty, 0] = sx[nonempty] / counts[nonempty]
    C[nonempty, 1] = sy[nonempty] / counts[nonempty]"""

PSEUDO = """ALGORİTMA K-Means(X, K, I, d, tohum)
Girdi : X = {x1, ..., xN} (2 boyutlu noktalar), K (küme sayısı),
        I (iterasyon sayısı), d(·,·) (mesafe fonksiyonu), tohum
Çıktı : merkezler μ1..μK, atamalar c1..cN, toplam hata J (inertia)

 1  idx ← FARKLI_İNDEKSLER_SEÇ(N, K, tohum)        ▷ LCG ile, iki dilde aynı
 2  for j ← 1 to K do  μj ← KOPYA(x[idx[j]])
 3  for t ← 1 to I do                              ▷ sabit iterasyon, erken durma yok
 4      for j ← 1 to K do  Sj ← (0, 0);  nj ← 0
 5      for i ← 1 to N do                          ▷ ATAMA ADIMI  — O(N·K)
 6          ci ← argmin j=1..K  d(xi, μj)          ▷ eşitlikte en küçük j
 7          S[ci] ← S[ci] + xi;   n[ci] ← n[ci] + 1
 8      for j ← 1 to K do                          ▷ GÜNCELLEME ADIMI — O(K)
 9          if nj > 0 then  μj ← Sj / nj           ▷ boş küme: merkez değişmez
10  J ← Σi d(xi, μ[ci])²
11  return μ, c, J"""


# ============================================================================ rapor
def build(C, toc_entries=None):
    cfg = C.cfg
    R = Report(f"{cfg['ders']} — K-Means: C++ ve Python")
    d = R.doc

    # ------------------------------------------------------------------ KAPAK
    for _ in range(3):
        R.p("", space_after=6)
    R.p(cfg["universite_bolum"], align="center", size=13)
    R.p(cfg["ders"], align="center", size=14, bold_prefix="")
    R.p(cfg["odev"], align="center", size=13)
    R.p("", space_after=30)
    t = R.p("", align="center")
    rr = t.add_run(cfg["baslik"])
    rr.bold = True
    from docx.shared import Pt, RGBColor
    rr.font.size = Pt(18)
    rr.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    R.p("", space_after=30)
    R.p("Grup Üyeleri", align="center", size=12, bold_prefix="")
    rows = [[m["ad_soyad"], m["ogrenci_no"]] for m in cfg["grup_uyeleri"]]
    R.table(["Ad Soyad", "Öğrenci No"], rows, [6.5, 4.0], align=["l", "c"], font_size=10.5)
    R.p("", space_after=20)
    R.p(f"Öğretim Üyesi: {cfg['ogretim_uyesi']}", align="center", size=11.5)
    R.p(f"Tarih: {cfg['tarih']}", align="center", size=11.5)
    R.page_break()

    # ------------------------------------------------------------------ İÇİNDEKİLER
    if toc_entries:
        R.toc(toc_entries)

    S = C.N
    NMAX, NMIN = C.NMAX, C.NMIN
    g = C.g
    r_py, r_np, r_pynp, r_o0 = (C.rng("py_oop_over_cpp_O2"), C.rng("py_numpy_over_cpp_O2"),
                                C.rng("py_oop_over_py_numpy"), C.rng("cpp_O0_over_cpp_O2"))
    t_cpp, t_py, t_np, t_o0, t_sl = (g("cpp_O2", NMAX), g("py_oop", NMAX), g("py_numpy", NMAX),
                                     g("cpp_O0", NMAX), g("py_slots", NMAX))
    rss = {c: g(c, NMAX, "peak_rss_mb") for c in ["cpp_O2", "cpp_O0", "py_oop", "py_slots", "py_numpy"]}
    bpp = {c: float(C.mm.loc[c, "bytes_per_point_slope"]) for c in C.mm.index}
    base = {c: float(C.mm.loc[c, "baseline_mb"]) for c in C.mm.index}
    sizeof_pt = next(r["sizeof_point"] for r in C.runs if r["lang"] == "cpp")
    cap_max = next(r["points_capacity"] for r in C.runs if r["lang"] == "cpp" and r["n"] == NMAX)
    tm_oop, tm_sl, tm_np = C.tmv("oop"), C.tmv("slots"), C.tmv("numpy")
    nsd = {c: float(C.sc.loc[c, "ns_per_distance_500k"]) for c in C.sc.index}
    slopes = {c: float(C.sc.loc[c, "loglog_slope_fit_time"]) for c in C.sc.index}
    n_dist = NMAX * K * ITERS
    max_sys_cfg = max(["cpp_O2", "cpp_O0", "py_oop", "py_slots", "py_numpy"], key=lambda c: g(c, NMAX, "sys_s"))
    on_cloud = cfg.get("olcum_yeri", "claude_bulut") == "claude_bulut"
    in_vm = bool(C.sys.get("hypervisor"))
    model = cfg.get("bilgisayar_modeli", "[Bilgisayar modeli]")
    host_os = cfg.get("ana_isletim_sistemi", "")
    _fill = [cfg["universite_bolum"], cfg["ogretim_uyesi"], cfg["github_baglantisi"], model] + \
            [m[k] for m in cfg["grup_uyeleri"] for k in ("ad_soyad", "ogrenci_no", "katki")]
    final = not any("[" in str(v) for v in _fill)          # yer tutucu kalmadıysa iç notları gösterme
    show_dist = cfg.get("onerilen_dagilim_tablosu", not final)
    pyv = tuple(int(x) for x in C.sys.get("python_version", "3.0").split(".")[:2])
    py_adaptive = pyv >= (3, 11)                             # PEP 659 uyarlanabilir yorumlayıcı var mı
    cloud_prev = None                                        # bulut ön ölçümünün oranları (varsa)
    cloud_bpp = None
    cloud_pyv = None
    _bs = os.path.join(ROOT, "results_bulut_yedek", "system_info.json")
    if not on_cloud and os.path.exists(_bs):
        cloud_pyv = json.load(open(_bs, encoding="utf-8")).get("python_version")
    _bm = os.path.join(ROOT, "results_bulut_yedek", "memory_model.csv")
    if not on_cloud and os.path.exists(_bm):
        cloud_bpp = float(pd.read_csv(_bm).set_index("config").loc["cpp_O2", "bytes_per_point_slope"])
    _bp = os.path.join(ROOT, "results_bulut_yedek", "speedup.csv")
    if not on_cloud and os.path.exists(_bp):
        cloud_prev = pd.read_csv(_bp)

    # =================================================================== 1. GİRİŞ
    R.h1("1. GİRİŞ", page_break=bool(toc_entries))
    R.p("Bu çalışmada aynı uygulama, K-Means kümeleme algoritması, hem C++ hem de Python ile nesne yönelimli "
        "olarak yazılmış ve iki dil; dil tasarımı, nesne yönelimli programlama (NYP) özellikleri, çalışma süresi, "
        "bellek kullanımı, ölçeklenebilirlik, işlemci kullanımı ve derleme süresi açılarından karşılaştırılmıştır. "
        "Amaç bir dili her alanda üstün ilan etmek değil, ölçümlere dayanarak hangi gereksinimde hangi dilin daha "
        "uygun olduğunu ortaya koymaktır.")

    R.h2("1.1 Uygulamanın Tanıtımı: K-Means Kümeleme")
    R.p("K-Means, etiketsiz bir veri kümesini önceden belirlenen K sayıda gruba (kümeye) ayıran, denetimsiz "
        "öğrenmenin en bilinen algoritmalarından biridir. Her küme bir merkez (centroid) ile temsil edilir; "
        "her nokta kendisine en yakın merkezin kümesine atanır ve merkezler, kümelerine atanan noktaların "
        "ortalaması olarak yeniden hesaplanır. Bu iki adımı dönüşümlü uygulayan yöntem Lloyd algoritması olarak "
        "bilinir [1]; \"k-means\" adı ise MacQueen'e aittir [2]. Algoritma müşteri segmentasyonu, görüntü sıkıştırma "
        "(renk nicemleme), vektör nicemleme ve belge gruplama gibi pek çok alanda kullanılır.")
    R.p(f"Bu çalışmadaki uygulama; Point, Cluster ve KMeans sınıflarından ve soyut DistanceMetric sınıfından "
        f"kalıtımla türetilen EuclideanDistance (Öklid) ve ManhattanDistance sınıflarından oluşur. Mesafe hesabı "
        f"sanal fonksiyonlar (çok biçimlilik) üzerinden yapılır. Deneyde {', '.join(tri(n) for n in S)} noktalık "
        f"veri setleri, sabit K = {K} küme ve sabit {ITERS} iterasyon ile kullanılmıştır.")

    R.h2("1.2 İkinci Dilin Tanıtımı: Python")
    R.p("Python, dinamik tipli, çok paradigmalı ve yüksek seviyeli bir programlama dilidir. Referans "
        f"gerçekleştirimi olan CPython (bu çalışmada sürüm {C.sys['python_version']}), kaynak kodu önce bytecode'a "
        "derler, ardından bu bytecode'u bir yorumlayıcı döngüsünde çalıştırır. Python'da her değer (sayılar dahil) "
        "bir nesnedir; bellek, referans sayımı ve döngüsel referansları temizleyen bir çöp toplayıcı ile otomatik "
        "olarak yönetilir. Sınıflar, kalıtım, çoklu kalıtım ve soyut temel sınıflar (abc modülü [11]) desteklenir. "
        "Python, NumPy [7] gibi C ile yazılmış kütüphaneleri sayesinde veri bilimi ve makine öğrenmesinde en yaygın "
        "kullanılan dillerden biridir.")
    R.p(f"C++ tarafında C++17 standardı ve {C.sys['cxx_version']} derleyicisi kullanılmıştır. C++ derlenen, "
        "statik tipli bir dildir; nesneler yığında (stack) veya kapsayıcıların içinde değer olarak tutulabilir, "
        "bellek RAII (kaynak edinimi ilklendirmedir) ve akıllı işaretçilerle yönetilir [13].")

    R.h2("1.3 Uygulamayı ve İkinci Dili Seçme Gerekçemiz")
    R.bullets([
        "**Ölçüme uygunluk:** K-Means çok sayıda küçük nesne (nokta) üretir ve iş yükü veri boyutu ile doğrusal "
        "büyür (O(N·K·I)). Bu nedenle N değiştirilerek çalışma süresi, bellek ve ölçeklenebilirlik kolayca ve "
        "kontrollü biçimde incelenebilir.",
        "**NYP özelliklerini sergilemesi:** Mesafe metriği doğal bir soyutlama noktasıdır; soyut sınıf, kalıtım, "
        "sanal fonksiyon ve çok biçimlilik gerçek bir ihtiyaç üzerinden kullanılır. Böylece \"sanal çağrının "
        "maliyeti\" de ölçülebilir hale gelir.",
        "**Belirgin dil farkları:** C++ (derlenen, statik tipli, değer semantiği, elle/RAII bellek yönetimi) ile Python "
        "(yorumlanan, dinamik tipli, her şeyin nesne olduğu, referans sayımı + çöp toplayıcı) bu iş yükünde birbirinden "
        "çok farklı davranır; farkların nedenleri açıklanabilir.",
        "**Pratik önem:** Python veri biliminde en yaygın dildir; \"Python yeterli mi, C++ ne zaman gerekli?\" sorusu "
        "gerçek projelerde sık karşılaşılan bir karardır. NumPy sürümü bu soruya doğrudan katkı sağlar.",
    ])

    R.h2("1.4 Literatürde Benzer Çalışmalar")
    R.p("Prechelt [3], aynı gereksinimleri (\"phonecode\" problemi) C, C++, Java, Perl, Python, Rexx ve Tcl ile "
        "yazılmış 80 program üzerinden; program uzunluğu, geliştirme eforu, çalışma süresi, bellek ve güvenilirlik "
        "açısından karşılaştırmıştır. Betik dillerinin (Python dahil) daha üretken olduğunu, C/C++'ın ise genellikle "
        "daha hızlı ve az bellek kullandığını; ayrıca aynı dildeki programcılar arasındaki farkların diller arası "
        "farklardan çoğu zaman büyük olduğunu raporlamıştır. Fourment ve Gillings [4], üç biyoinformatik algoritmasını "
        "C, C++, C#, Java, Perl ve Python ile gerçekleyip hız ve bellek ölçmüş; C ve C++'ın en hızlı ve en az bellek "
        "kullanan diller olduğunu, ancak bu dillerde daha fazla kod satırı yazıldığını bulmuştur. Pereira ve "
        "arkadaşları [5], 27 dili 10 problem üzerinde enerji, süre ve bellek açısından karşılaştırmış; derlenen "
        "dillerin genelde en verimli, yorumlanan dillerin (Python dahil) en az verimli gruplar arasında yer aldığını "
        "göstermiştir. Bu çalışmalar büyük ölçüde \"The Computer Language Benchmarks Game\" [6] gibi küçük ve iyi "
        "tanımlanmış test programlarına dayanır.")
    R.p("**Benzer yönler:** Biz de aynı algoritmayı iki dilde yazıp süre, bellek ve kod satırı sayısını ölçtük; "
        "C++'ın daha hızlı ve bellek açısından daha verimli olduğu genel sonucu literatürle uyumludur.", space_after=4)
    R.p("**Farklı yönler:** (i) Biz tek bir uygulamaya odaklandık ve iki dilde sınıf yapısını bilinçli olarak birebir "
        "paralel tuttuk; böylece farklar algoritmadan değil dilden kaynaklanır. (ii) Sonuçların doğruluğunu iki dilin "
        "bit düzeyinde aynı merkezleri bulmasıyla doğruladık. (iii) Yalnızca \"hangisi hızlı\" sorusuna değil "
        "\"fark nereden geliyor\" sorusuna da yanıt aramak için dil içi varyantlar ekledik: derleyici optimizasyonu "
        "(-O0/-O2), sanal çağrı yerine şablon (template) kullanımı, Python'da __slots__ ve NumPy. (iv) Ölçeklenebilirliği "
        "dört farklı veri boyutunda inceledik. " +
        ("(v) Python'un güncel sürümünü (3.11 ile gelen uyarlanabilir yorumlayıcı [9] dahil) kullandık; Prechelt'in "
         "çalışması 2000 yılına aittir. " if py_adaptive else
         f"(v) Python {C.sys.get('python_version')} ile ölçüm yaptık ve Python sürümünün etkisini de tartıştık (3.11 ile "
         "gelen uyarlanabilir yorumlayıcı [9]); Prechelt'in çalışması 2000 yılına aittir. ") +
        "Buna karşılık, enerji tüketimini ölçmedik ve "
        "her dil için tek bir gerçekleştirim kullandık; Prechelt'in vurguladığı programcıdan kaynaklanan farklar bu "
        "çalışmanın kapsamı dışındadır.")

    # =================================================================== 2. ALGORİTMA
    R.h1("2. UYGULAMANIN ALGORİTMASI")
    R.h2("2.1 Problem Tanımı")
    R.p("N adet noktadan oluşan X = {x1, …, xN} kümesi ve küme sayısı K verildiğinde K-Means, her noktanın kendi "
        "küme merkezine uzaklığının karelerinin toplamını (toplam hata, inertia) en aza indirmeyi amaçlar: "
        "J = Σi ‖xi − μc(i)‖². Bu problemin kesin çözümü genel durumda hesaplama açısından zordur; Lloyd algoritması [1] "
        "J'yi her adımda azaltan (artırmayan) yinelemeli bir sezgisel yöntemdir ve yerel bir minimuma yakınsar.")

    R.h2("2.2 Algoritmanın Adımları (Dilden Bağımsız)")
    R.numbered([
        "**Girdi:** N adet 2 boyutlu nokta, küme sayısı K, iterasyon sayısı I ve bir mesafe fonksiyonu d.",
        "**Başlangıç:** Noktalar arasından K tanesi başlangıç merkezi olarak seçilir. Ölçümün iki dilde birebir aynı "
        "işi yapması için seçim, iki dilde de aynı şekilde yazılmış 64 bitlik bir doğrusal eşlik üreteci (LCG, "
        "x ← (a·x + c) mod 2^64 [14]) ile sabit tohumdan (42) yapılır; tekrar eden indeksler atlanır.",
        "**Atama adımı:** Her nokta, mesafe fonksiyonuna göre kendisine en yakın merkeze atanır (eşitlik durumunda "
        "küçük indeksli küme seçilir). Aynı geçişte her kümenin koordinat toplamları ve üye sayısı biriktirilir.",
        "**Güncelleme adımı:** Her kümenin merkezi, toplamların üye sayısına bölünmesiyle (ortalama) güncellenir. "
        "Boş kalan bir kümenin merkezi değiştirilmez.",
        f"**Tekrar:** 3. ve 4. adımlar sabit sayıda (I = {ITERS}) tekrarlanır. Adil ölçüm için erken durma "
        "kullanılmamıştır; böylece iki dil her zaman tam olarak aynı sayıda işlem yapar.",
        "**Çıktı:** Son merkezler, her noktanın küme ataması ve toplam hata (inertia) döndürülür.",
    ])
    R.p("Öklid mesafesi d(a, b) = √((ax − bx)² + (ay − by)²), Manhattan mesafesi d(a, b) = |ax − bx| + |ay − by| "
        "olarak tanımlanmıştır. Mesafe fonksiyonu algoritmanın dışından verilen değiştirilebilir bir bileşendir; "
        "nesne yönelimli tasarımda bu, soyut bir sınıf ve türetilmiş sınıflarla modellenir.")

    R.h2("2.3 Sözde Kod")
    R.code_block(PSEUDO, title="Sözde kod 1. Sabit iterasyonlu Lloyd K-Means algoritması", size=8)

    R.h2("2.4 Akış Diyagramı")
    R.figure(os.path.join(RFIG, "akis_diyagrami.png"), 10.5,
             "K-Means algoritmasının akış diyagramı (atama ve güncelleme adımları kesikli çerçeveyle gösterilmiştir).")

    R.h2("2.5 UML Sınıf Diyagramı")
    R.figure(os.path.join(RFIG, "uml_sinif_diyagrami.png"), 16,
             "Uygulamanın UML sınıf diyagramı (iki dilde aynı sınıf yapısı kullanılmıştır).")
    R.p("**Point** bir veri noktasını (x, y) ve atandığı küme indeksini tutar. **DistanceMetric** soyut sınıfı "
        "distance() işlemini tanımlar ama gerçeklemez; **EuclideanDistance** ve **ManhattanDistance** bu sınıftan "
        "kalıtımla türetilir ve distance() metodunu kendi formülleriyle gerçekler. **Cluster** bir kümenin merkezini "
        "ve güncelleme için gereken toplamları tutar; üyelerin kopyasını saklamaz. **KMeans** algoritmayı yürütür; "
        "bir DistanceMetric nesnesine sahiptir (bileşim) ve mesafeyi bu nesne üzerinden çağırır. KMeans, metriğin "
        "hangi somut sınıftan olduğunu bilmez: Öklid yerine Manhattan nesnesi verildiğinde KMeans kodu değişmeden "
        "farklı davranır. Bu, çok biçimliliğin (polymorphism) uygulamadaki karşılığıdır. **Lcg** ise iki dilde aynı "
        "başlangıç merkezlerini üreten yardımcı sınıftır.")

    R.h2("2.6 Karmaşıklık Analizi")
    R.p(f"**Zaman:** Atama adımında her iterasyonda N·K mesafe hesaplanır; her mesafe O(d) işlem gerektirir "
        f"(d = boyut = 2). Güncelleme adımı, toplamlar atama sırasında biriktirildiği için O(K·d)'dir. Toplam zaman "
        f"karmaşıklığı **O(N·K·I·d)** olur. Bu çalışmadaki en büyük deneyde N = {tri(NMAX)}, K = {K}, I = {ITERS} "
        f"için {tri(n_dist)} mesafe hesabı yapılır. K, I ve d sabit tutulduğundan sürenin N ile doğrusal artması "
        f"beklenir.")
    R.p("**Bellek:** Noktalar O(N·d), atamalar O(N), merkezler ve toplamlar O(K·d) yer kaplar; toplam **O(N·d + K·d)**. "
        "Döngü tabanlı gerçekleştirim N×K boyutlu bir mesafe matrisi oluşturmaz. Buna karşılık NumPy sürümü her "
        "iterasyonda N×K boyutlu geçici diziler oluşturduğundan ek olarak O(N·K) bellek kullanır (bkz. Bölüm 4.6).")

    # =================================================================== 3. TASARIM
    R.h1("3. UYGULAMANIN PROGRAMLAMA DİLLERİNE GÖRE TASARIMI")
    R.h2("3.1 Genel Yaklaşım")
    R.p("İki gerçekleştirim, yan yana karşılaştırılabilmesi için yapısal olarak birbirine paralel yazılmıştır: aynı "
        "sınıflar, aynı metot adları (dilin adlandırma geleneğine uyarlanarak) ve aynı işlem sırası kullanılmıştır. "
        "Toplama sırası bile aynı tutulduğu için iki dilin kayan noktalı sonuçları bit düzeyinde aynıdır (Bölüm 4.3). "
        "Python'da yalnızca, dilde yaygın olan küçük bir iyileştirme yapılmıştır: sık kullanılan öznitelikler "
        "(self.metric gibi) döngü öncesinde yerel değişkene alınmıştır; C++ derleyicisi bunu zaten kendiliğinden yapar.")
    R.table(["Kavram", "C++ dosyası", "Python dosyası"], [
        ["Point", "include/Point.hpp", "kmeans_py/point.py"],
        ["DistanceMetric + türevleri", "include/DistanceMetric.hpp", "kmeans_py/distance.py"],
        ["Cluster", "include/Cluster.hpp", "kmeans_py/cluster.py"],
        ["KMeans", "include/KMeans.hpp, src/KMeans.cpp", "kmeans_py/kmeans.py"],
        ["LCG (başlangıç merkezleri)", "include/Lcg.hpp", "kmeans_py/lcg.py"],
        ["CSV okuma", "include/DataLoader.hpp, src/DataLoader.cpp", "kmeans_py/data_io.py"],
        ["Komut satırı programı", "src/main.cpp", "main.py"],
        ["Ek deney varyantları", "include/DispatchVariants.hpp", "kmeans_inlined.py, kmeans_numpy.py"],
    ], [4.2, 6.3, 5.5], caption="Sınıfların iki dildeki dosya karşılıkları.", align=["l", "l", "l"])

    R.h2("3.2 Soyut Sınıf")
    R.code_side_by_side(CPP_ABS, PY_ABS, "Soyut sınıf: C++ saf sanal fonksiyon ile Python ABC + @abstractmethod.")
    R.p("Her iki dilde de DistanceMetric'ten doğrudan nesne üretilemez; fark, hatanın **ne zaman** yakalandığıdır. "
        "C++'ta en az bir saf sanal (= 0) fonksiyonu olan sınıf soyuttur ve bu sınıftan nesne oluşturmaya çalışmak "
        "**derleme** hatasıdır. Python'da soyutluk bir dil kuralı değil, abc modülünün sağladığı bir mekanizmadır [11]: "
        "@abstractmethod ile işaretlenmiş metodu gerçeklemeyen bir sınıftan nesne oluşturulmaya çalışıldığında hata "
        "**çalışma anında** (TypeError) ortaya çıkar. C++'ta taban sınıfın yıkıcısı virtual tanımlanmıştır; aksi halde "
        "unique_ptr<DistanceMetric> türetilmiş nesneyi silerken yalnızca taban yıkıcıyı çağırırdı. Python'da nesne "
        "yok etme otomatik olduğu için böyle bir gereksinim yoktur.")

    R.h2("3.3 Kalıtım ve Çok Biçimlilik")
    R.code_side_by_side(CPP_INH, PY_INH, "Kalıtım: EuclideanDistance sınıfının iki dildeki tanımı.")
    R.p("C++'ta override anahtar sözcüğü, metodun gerçekten bir sanal fonksiyonu ezdiğini derleyiciye denetletir "
        "(imza uyuşmazsa derleme hatası). final ise sınıftan daha fazla türetme yapılmasını engeller. Python'da aynı "
        "isimli metodun alt sınıfta tanımlanması yeterlidir; denetim yoktur.")
    R.code_side_by_side(CPP_POLY, PY_POLY, "Çok biçimli çağrı: atama adımında mesafe metriğinin kullanımı.")
    R.p("İki kod neredeyse satır satır aynıdır, ancak çağrının çalışma şekli farklıdır. C++'ta `metric_->distance(...)` "
        "çağrısı **sanal fonksiyon tablosu (vtable)** üzerinden yapılır: nesnenin içindeki gizli işaretçi ile sınıfın "
        "fonksiyon tablosuna gidilir ve tablodaki adrese dolaylı bir çağrı yapılır. Derlenmiş -O2 kodu incelendiğinde "
        "(objdump) bu çağrının \"call *0x10(%rax)\" biçiminde dolaylı çağrı olarak kaldığı görülmüştür; derleyici, "
        "metriğin tipini bilmediği için fonksiyonu döngünün içine alamaz (inline edemez). Python'da ise "
        "metric.distance ifadesi her çalıştığında, nesnenin sınıfında (ve gerekirse üst sınıflarda, MRO sırasıyla) "
        "\"distance\" adı **dinamik olarak** aranır. Python'da bir nesnenin DistanceMetric'ten türemiş olması bile "
        "gerekmez: distance metodu olan her nesne kullanılabilir (duck typing). CPython 3.11 ve sonraki sürümler bu "
        "aramayı uyarlanabilir yorumlayıcıyla [9] önbelleğe alarak hızlandırır" +
        ("." if py_adaptive else f"; ölçümlerde kullanılan {C.sys.get('python_version')} sürümünde bu özellik yoktur."))

    R.h2("3.4 Nesne Oluşturma, Bellek Yönetimi ve Nesne Yaşam Süresi")
    R.code_side_by_side(CPP_MEM, PY_MEM, "Nesneler ve bellek: Point sınıfı, nokta koleksiyonu ve sahiplik.")
    R.p(f"C++'ta Point {sizeof_pt} baytlık bir değerdir ve std::vector<Point> içinde noktalar bellekte **bitişik** "
        "olarak, yan yana durur. Döngü bir noktadan diğerine geçerken işlemci önbelleği (cache) ve donanımsal ön "
        "getirme (prefetch) verimli çalışır. Metrik nesnesinin sahipliği std::unique_ptr ile ifade edilmiştir: KMeans "
        "nesnesi kapsam dışına çıktığında metrik otomatik olarak silinir (RAII); programda hiç new/delete yazılmamıştır. "
        "Python'da her Point ayrı bir heap nesnesidir; liste yalnızca bu nesnelere işaretçi tutar. x ve y değerleri de "
        f"ayrı float nesneleridir (her biri {C.obj['getsizeof_float']} bayt). Bu nedenle bir nokta Python'da "
        f"yaklaşık {tr(tm_oop, 0)} bayt yer kaplar (Bölüm 4.6). Nesneler, referans sayısı sıfıra indiğinde hemen, "
        "döngüsel referans durumunda ise çöp toplayıcı tarafından serbest bırakılır.")
    R.code_side_by_side(CPP_VAL, PY_VAL, "Değer semantiği ve referans semantiği: küme merkezinin kopyalanması.")
    R.p("Bu küçük ama önemli fark, iki dilin nesne modelini iyi özetler. C++'ta bir nesneyi başka bir değişkene "
        "atamak (ya da üye olarak saklamak) varsayılan olarak **kopya** oluşturur. Python'da atama yalnızca "
        "**referansı** kopyalar; iki değişken aynı nesneyi gösterir. Python sürümünde merkez kopyalanmasaydı, merkezin "
        "güncellenmesi başlangıç merkezi olarak seçilen veri noktasını da değiştirirdi. Bu hata C++'ta doğal olarak oluşmaz.")

    R.h2("3.5 Tip Sistemi")
    R.code_side_by_side(CPP_TYPE, PY_TYPE, "Statik ve dinamik tipleme: hatanın yakalandığı an.")
    R.p("C++ statik tiplidir: her değişkenin tipi derleme zamanında bellidir ve tip hataları program çalışmadan "
        "yakalanır. Derleyici tip bilgisini kullanarak a.x - b.x işlemini tek bir makine komutuna çevirebilir. Python "
        "dinamik tiplidir: tip, değişkene değil değere aittir ve her işlemde kontrol edilir. a.x - b.x ifadesi her "
        "çalıştığında yorumlayıcı iki nesnenin tipine bakar, uygun çıkarma işlemini bulur ve sonuç için yeni bir float "
        "nesnesi oluşturur. Tip ipuçları (type hints) okunabilirliği ve araç desteğini artırır, ancak çalışma anında "
        "zorunlu tutulmaz. Bu esneklik geliştirmeyi hızlandırır; bedeli ise hem performans hem de hataların geç "
        "yakalanmasıdır. Kodumuzda KMeans kurucusuna isinstance kontrolü eklenerek bu açık kısmen kapatılmıştır.")

    R.h2("3.6 Kapsülleme")
    R.code_side_by_side(CPP_ENC, PY_ENC, "Kapsülleme: private üyeler ile Python'daki alt çizgi geleneği.")
    R.p("C++'ta private üyelere sınıf dışından erişim derleyici tarafından engellenir. Python'da erişim belirleyici "
        "yoktur; başında alt çizgi olan adlar (_count) \"iç kullanım\" anlamına gelen bir **gelenektir** ve dil "
        "tarafından zorlanmaz. Python'da salt okunur erişim, @property ile setter tanımlamadan sağlanabilir. Sonuçta C++ "
        "kapsüllemeyi dil düzeyinde garanti eder; Python ise programcının disiplinine güvenir (\"we are all consenting "
        "adults\" yaklaşımı).")

    R.h2("3.7 Derleme ve Yorumlama")
    R.p("C++ kodu g++ ile doğrudan makine koduna derlenir. -O2 seçeneğiyle derleyici fonksiyonları satır içine alır, "
        "değişkenleri yazmaçlarda tutar ve döngüleri iyileştirir; -O0 ile bu iyileştirmeler yapılmaz (Bölüm 4.4'te "
        "etkisi ölçülmüştür). CPython ise kaynak kodu çalıştırmadan hemen önce bytecode'a derler (__pycache__/*.pyc) "
        "ve bu bytecode'u bir yorumlayıcı döngüsünde komut komut çalıştırır. Python 3.11 ile gelen uyarlanabilir "
        "yorumlayıcı [9], sık çalışan komutları gözlenen tiplere göre özelleştirerek hızlandırır, ancak makine koduna "
        "derleme yapmaz" + ("" if py_adaptive else f" (ölçümlerde kullanılan Python {C.sys.get('python_version')} bu "
        "yorumlayıcıyı içermez)") + ". Bu fark, iki dil arasındaki süre farkının temel nedenidir.")

    R.h2("3.8 NumPy Sürümünün Tasarımı")
    R.p("Ek deney için aynı algoritma NumPy [7] ile yazılmıştır. Sınıf yapısı (soyut metrik, iki türev ve KMeans sınıfı) "
        "korunmuştur; fark, noktaların tek tek Point nesneleri yerine (N, 2) boyutlu bitişik bir float64 dizisinde "
        "tutulması ve döngülerin Python yorumlayıcısında değil NumPy'nin C ile yazılmış iç döngülerinde çalışmasıdır.")
    R.code_block(NP_SNIPPET, title="Kod 1. NumPy sürümünde mesafe matrisi ve bir iterasyon (kmeans_numpy.py)")

    R.h2("3.9 Kod Satırı Sayısı")
    loc_rows = []
    for lab, gc, gp in [("Sınıflar (çekirdek uygulama)", "cpp_core", "py_core"),
                        ("Komut satırı programı (main)", "cpp_main", "py_main"),
                        ("Ek deney varyantları", "cpp_extra", "py_extra")]:
        loc_rows.append([lab, f"{C.loc_sum(gc)} ({C.loc_sum(gc, 'total_lines')})",
                         f"{C.loc_sum(gp)} ({C.loc_sum(gp, 'total_lines')})"])
    R.table(["Kod grubu", "C++: kod satırı (toplam)", "Python: kod satırı (toplam)"], loc_rows, [6.4, 4.8, 4.8],
            caption="Kod satırı sayıları (boş satırlar, yorumlar ve docstring'ler hariç; parantez içinde tüm satırlar).",
            note="Python çekirdeğine ek deneyde kullanılan PointSlots sınıfı da dahildir; C++ çekirdeğine başlık "
                 "dosyalarındaki bildirimler dahildir. Sayım benchmark/count_loc.py ile yapılmıştır.")
    cc, pc = C.loc_sum("cpp_core"), C.loc_sum("py_core")
    R.p(f"Aynı sınıf yapısı Python'da {pc}, C++'ta {cc} kod satırı tutmuştur (Python {pct(100 * (cc - pc) / cc)} daha "
        "kısa). Farkın kaynağı tip bildirimleri, başlık/kaynak dosya ayrımı (bildirimin iki kez yazılması), const/noexcept "
        "gibi niteleyiciler ve kurucu ilklendirme listeleridir. Fark, literatürdeki bulgularla [3, 4] aynı yöndedir; "
        "ancak NYP yapısı korunduğu için betik dillerinde sık görülen büyük oranlara ulaşmamıştır.")

    R.h2("3.10 Özet Karşılaştırma")
    R.table(["Özellik", "C++", "Python"], [
        ["Soyut sınıf", "Saf sanal fonksiyon (= 0); derleme zamanı", "abc.ABC + @abstractmethod; çalışma anı"],
        ["Kalıtım / ezme", "public kalıtım, override/final denetimi", "class Alt(Taban); denetim yok"],
        ["Çok biçimlilik", "virtual + vtable (dolaylı çağrı)", "Dinamik ad arama, duck typing"],
        ["Derleme zamanı çok biçimlilik", "Şablonlar (template)", "Yok (gerek de yok)"],
        ["Nesne yerleşimi", "Değer; vektörde bitişik", "Heap'te ayrı nesne; listede işaretçi"],
        ["Bellek yönetimi", "RAII, unique_ptr; çöp toplayıcı yok", "Referans sayımı + çöp toplayıcı"],
        ["Atama", "Kopya (değer semantiği)", "Referans kopyası"],
        ["Tip sistemi", "Statik, derleme zamanı", "Dinamik; tip ipuçları zorunlu değil"],
        ["Kapsülleme", "private/protected/public (zorunlu)", "_ geleneği, @property"],
        ["Çalıştırma", "Makine koduna derleme", "Bytecode + yorumlayıcı"],
    ], [4.0, 6.0, 6.0], caption="İki dilin bu uygulamada kullanılan NYP özelliklerinin özeti.", align=["l", "l", "l"],
        font_size=8.5)

    # =================================================================== 4. ÖLÇÜM DENEYİ
    R.h1("4. UYGULAMANIN ÖLÇÜM DENEYİ")
    R.h2("4.1 Deney Ortamı")
    sy = C.sys
    if on_cloud:
        place = "Claude (Anthropic) kod çalıştırma ortamı: bulut tabanlı Linux sanal makinesi"
    else:
        place = f"Grup üyesinin kendi bilgisayarı: {model}" + (f" ({host_os})" if host_os else "")
        if in_vm:
            place += "; ölçümler bu bilgisayarda çalışan Linux sanal makinesinde yapıldı"
    env_rows = [
        ["Ölçüm yeri", place],
        ["İşlemci", f"{sy.get('cpu_model', '')}"],
        ["Mantıksal çekirdek sayısı", f"{sy.get('cpu_logical_cores', '')} (çekirdek başına iş parçacığı: {sy.get('cpu_threads_per_core', '-')})"
                                      + (" — sanal makineye ayrılan" if (in_vm and not on_cloud) else "")],
        ["Önbellek (L1d / L2 / L3)", f"{sy.get('cache_l1d', '-')} / {sy.get('cache_l2', '-')} / {sy.get('cache_l3', '-')}"],
        ["Sanallaştırma", f"{sy.get('hypervisor') or 'yok'} ({sy.get('virtualization_type') or '-'})"],
        ["Bellek (RAM)", f"{tr(float(sy.get('ram_gb', 0)), 2)} GB"
                         + (" (sanal makineye ayrılan)" if (in_vm and not on_cloud) else "")],
        ["İşletim sistemi / çekirdek", f"{sy.get('os', '')} / "
                                       f"{'Linux ' if sy.get('platform') == 'Linux' else ''}{sy.get('kernel', '')}"],
        ["C++ derleyicisi", sy.get("cxx_version", "")],
        ["Derleme bayrakları", "Ana deney: -std=c++17 -O2 · Ek kıyas: -std=c++17 -O0 (her ikisi -march yok)"],
        ["Python yorumlayıcısı", f"{sy.get('python_impl', '')} {sy.get('python_version', '')} (standart ayarlar)"],
        ["Kütüphaneler", f"NumPy {sy.get('numpy_version')}, pandas {sy.get('pandas_version')}, matplotlib "
                         f"{sy.get('matplotlib_version')}, psutil {sy.get('psutil_version')}"],
    ]
    R.table(["Özellik", "Değer"], env_rows, [4.6, 11.4], caption="Deney ortamı (benchmark/sysinfo.py ile komutlardan "
            "otomatik toplanmıştır: lscpu, /proc/meminfo, /etc/os-release, g++ --version, python --version).",
            align=["l", "l"], font_size=8.5)
    if on_cloud:
        R.p("**Not:** Ölçümler, yapay zeka asistanı Claude'un kod çalıştırma ortamı olan bulut tabanlı bir Linux sanal "
            "makinesinde Claude tarafından çalıştırılmıştır (Bölüm 6.2). Paylaşımlı bir sanal makinede başka iş yükleri "
            "ölçümleri etkileyebilir; bu nedenle her ölçümün standart sapması da verilmiştir. Tüm deney tek komutla "
            "(python run_all.py) başka bir bilgisayarda tekrarlanabilir.")
    else:
        vm_txt = (f" Ölçümler, Claude masaüstü uygulamasının bu bilgisayar üzerinde çalıştırdığı Linux sanal makinesinde "
                  f"({sy.get('hypervisor')}) yürütülmüştür. Bu nedenle tablodaki işletim sistemi Linux'tur ve bellek satırı "
                  "sanal makineye ayrılan belleği gösterir; işlemci, bilgisayarın fiziksel işlemcisidir."
                  if in_vm else "")
        R.p(f"**Not:** Ölçümler grup üyesinin kendi bilgisayarında ({model}"
            + (f", ana işletim sistemi: {host_os}" if host_os else "") + ") yapılmıştır." + vm_txt +
            " Aynı deney daha önce Claude'un bulut ortamında ön ölçüm olarak da çalıştırılmıştır; rapordaki sayıların "
            "tamamı bu bilgisayardaki ölçümlerden alınmıştır (Bölüm 6.2). Her ölçümün standart sapması da verilmiştir.")

    R.h2("4.2 Deney Yöntemi")
    md = C.meta
    R.table(["Parametre", "Değer"], [
        ["Veri", f"Sabit tohumla (seed = {md['seed']}) üretilmiş, {md['n_components']} Gauss kümesinden oluşan 2 boyutlu "
                 "sentetik veri. Veri bir kez üretilip CSV'ye yazıldı; iki dil aynı dosyaları okudu."],
        ["Nokta sayıları (N)", ", ".join(tri(n) for n in S)],
        ["Küme sayısı (K) / iterasyon (I)", f"{K} / {ITERS} (erken durma yok)"],
        ["Başlangıç merkezleri", "LCG (tohum 42) ile seçilen K nokta; iki dilde birebir aynı"],
        ["Ana deney metriği", "Öklid (ek deney: Manhattan)"],
        ["Tekrar sayısı", f"Her ölçüm {C.reps} kez; ortalama ve örneklem standart sapması (ayrıca en küçük değer)"],
        ["Çalıştırma sırası", "tekrar → N → yapılandırma (tekrar döngüsü en dışta); ölçümden önce her yapılandırma "
                              "bir kez ısınma amaçlı çalıştırıldı (kaydedilmedi)"],
        ["Toplam çalıştırma", f"{len(C.raw)} süre ölçümü + {len(C.tm) * C.reps} tracemalloc ölçümü"],
    ], [4.6, 11.4], caption="Deney parametreleri.", align=["l", "l"], font_size=8.5)
    R.p("**Ölçülen büyüklükler ve ölçüm yöntemleri:**", space_after=2)
    R.bullets([
        "**Kümeleme (fit) süresi:** Yalnızca fit() çağrısı; C++'ta std::chrono::steady_clock, Python'da "
        "time.perf_counter ile programın içinden ölçüldü. Dosya okuma süresi ayrıca ölçüldü ve ayrı raporlandı.",
        "**Tepe bellek (peak RSS):** Sürecin ömrü boyunca fiziksel bellekte kapladığı en yüksek miktar. Linux "
        "çekirdeğinin tuttuğu VmHWM değeri, program bitmeden hemen önce /proc/self/status dosyasından okundu [16]. "
        "(İlk denemede alt süreç rusage değerinin, süreci başlatan Python betiğinin belleğini de içerdiği fark edildi; "
        "bu yüzden bu yönteme geçildi.)",
        "**Nesne belleği:** Python'da veri yapısının kapladığı bellek tracemalloc [12] ile, C++'ta sizeof(Point) ile "
        "ölçüldü. Ayrıca tepe belleğin N'ye göre doğrusal regresyonunun eğimi \"nokta başına bellek\" olarak hesaplandı.",
        "**İşlemci kullanımı:** Sürecin kullanıcı (user) ve çekirdek (sys) CPU süreleri işletim sisteminden "
        "(os.wait4 / rusage) alındı; CPU kullanım oranı = (user + sys) / duvar saati süresi.",
        "**Derleme süresi:** C++ programının -O0 ve -O2 ile derlenme süresi; Python için yorumlayıcı başlatma, bytecode "
        "derleme (compileall -f) ve modül içe aktarma süreleri.",
        "**Doğruluk:** Her çalıştırmanın merkezleri, inertia değeri ve küme boyutları referans çalıştırma (C++ -O2) ile "
        "karşılaştırıldı.",
    ])

    R.h2("4.3 Doğruluk Kontrolü")
    co = C.corr
    n_bit = int(co.bit_identical_centroids.sum())
    np_rows = co[co.config == "py_numpy"]
    R.p(f"Toplam {len(co)} çalıştırmanın tamamı kontrolden geçmiştir. {n_bit} çalıştırmada son merkezler referansla "
        "**bit düzeyinde aynıdır** (fark tam olarak 0) ve tüm çalıştırmalarda her kümedeki nokta sayısı aynıdır. Saf "
        "Python ve C++ (-O0, -O2, şablon, doğrudan) sürümlerinin inertia değerleri de bit düzeyinde aynıdır. NumPy "
        f"sürümünde merkezler yine aynı, inertia ise en fazla {_sci(float(np_rows.inertia_rel_diff.max()))} "
        "bağıl farkla aynıdır; bu fark np.sum'ın sayıları farklı bir sırayla (ikili ağaç biçiminde) toplamasından "
        "kaynaklanır. Bu sonuç iki dilin aynı işi yaptığını, dolayısıyla süre ve bellek karşılaştırmasının anlamlı "
        "olduğunu gösterir. Aynılığın nedeni, iki dilin de IEEE-754 çift duyarlıklı sayılar kullanması ve toplama "
        "sırasının bilinçli olarak aynı tutulmasıdır.")
    R.figure(os.path.join(FIG, "kumeleme_sonucu.png"), 10.5,
             f"{tri(NMIN)} noktalık veride başlangıç merkezleri ile C++ ve Python'un bulduğu son merkezler "
             "(iki dilin merkezleri üst üste düşmektedir).")

    # --- 4.4 Süre
    R.h2("4.4 Çalışma Süresi Sonuçları")
    cfgs = [("cpp_O2", "C++ -O2"), ("cpp_O0", "C++ -O0"), ("py_oop", "Python (saf)"), ("py_slots", "Python __slots__"),
            ("py_numpy", "Python+NumPy")]
    rows = [[tri(n)] + [pm(g(c, n), g(c, n, stat="std")) for c, _ in cfgs] for n in S]
    R.table(["N"] + [h for _, h in cfgs], rows, [1.8, 2.84, 2.84, 2.84, 2.84, 2.84],
            caption=f"Kümeleme (fit) süresi [s], {C.reps} tekrar ortalaması ± standart sapma (Öklid, K = {K}, I = {ITERS}).",
            font_size=8.5)
    R.figure(os.path.join(FIG, "sure_vs_N.png"), 16,
             "Kümeleme süresinin nokta sayısına göre değişimi: (a) doğrusal eksenler, (b) logaritmik y ekseni.")
    sprow = lambda col: [tr(float(v), 1) + "×" for v in C.sp[col]]  # noqa: E731
    R.table(["Oran", *[tri(n) for n in S]], [
        ["Saf Python / C++ -O2", *sprow("py_oop_over_cpp_O2")],
        ["Python __slots__ / C++ -O2", *sprow("py_slots_over_cpp_O2")],
        ["NumPy / C++ -O2", *sprow("py_numpy_over_cpp_O2")],
        ["Saf Python / NumPy", *sprow("py_oop_over_py_numpy")],
        ["C++ -O0 / C++ -O2", *sprow("cpp_O0_over_cpp_O2")],
        ["Saf Python / C++ -O0", *sprow("py_oop_over_cpp_O0")],
        ["Sürecin tamamı (duvar): Saf Python / C++ -O2", *sprow("wall_py_oop_over_cpp_O2")],
    ], [6.0, 2.5, 2.5, 2.5, 2.5], caption="Kümeleme süresi oranları (kaç kat yavaş). Son satır, yorumlayıcı başlatma ve "
       "dosya okuma dahil sürecin toplam süresinin oranıdır.", font_size=8.5)
    R.figure(os.path.join(FIG, "hizlanma_oranlari.png"), 13.5, "Veri boyutuna göre kümeleme süresi oranları.")
    R.p("**Yorum:** ", space_after=2)
    R.p(f"Saf Python sürümü, C++ -O2 sürümünden veri boyutuna bağlı olarak **{tr(r_py[0], 0)}–{tr(r_py[1], 0)} kat** "
        f"yavaştır (N = {tri(NMAX)}'de {fs(t_py)} s'ye karşı {fs(t_cpp)} s). Mesafe hesabı başına düşen süre C++ -O2'de "
        f"yaklaşık {tr(nsd['cpp_O2'], 1)} ns, saf Python'da yaklaşık {tr(nsd['py_oop'], 0)} ns'dir. Bu farkın başlıca "
        "nedenleri şunlardır:")
    R.bullets([
        "**Yorumlama yükü:** C++'ta dx*dx + dy*dy birkaç makine komutudur. Python'da her işlem (öznitelik okuma, çıkarma, "
        "çarpma, karşılaştırma) ayrı bir bytecode komutudur ve yorumlayıcı döngüsünden geçer.",
        "**Dinamik tipleme:** Her aritmetik işlemde işlenenlerin tipi kontrol edilir; derleyicinin tip bilgisine "
        "dayanarak yaptığı iyileştirmeler yapılamaz.",
        "**Her sayının bir nesne olması:** Python'da her ara sonuç (dx, dy, dx*dx, …) heap'te yeni bir float nesnesidir; "
        "oluşturulması ve referans sayımıyla geri verilmesi zaman alır. C++'ta bu değerler işlemci yazmaçlarında kalır.",
        "**Bellek yerleşimi:** C++'ta noktalar bitişiktir; Python'da her nokta ve her koordinat ayrı nesne olduğundan "
        "bellek erişimi dağınıktır ve önbellek daha az verimli kullanılır.",
        "**Derleyici optimizasyonları:** -O2 ile fonksiyonlar satır içine alınır, değişkenler yazmaçlarda tutulur. "
        f"Aynı C++ kodu -O0 ile {tr(r_o0[0], 1)}–{tr(r_o0[1], 1)} kat yavaşlamaktadır; yani C++'ın hızının önemli bir kısmı "
        f"dilin kendisinden değil derleyicinin iyileştirmelerinden gelir. İyileştirmesiz C++ bile saf Python'dan "
        f"{tr(float(C.sp.py_oop_over_cpp_O0.min()), 1)}–{tr(float(C.sp.py_oop_over_cpp_O0.max()), 1)} kat hızlıdır.",
    ])
    R.p(f"NumPy sürümü saf Python'dan {tr(r_pynp[0], 1)}–{tr(r_pynp[1], 1)} kat hızlıdır ve C++ -O2'nin "
        f"{tr(r_np[0], 1)}–{tr(r_np[1], 1)} katı süreye iner. Çünkü N·K mesafe hesabının her biri için yorumlayıcıya "
        "dönülmez; her iterasyonda yalnızca birkaç NumPy çağrısı yapılır ve asıl döngüler C ile yazılmış, tip "
        "bilgisi sabit (float64) iç döngülerde çalışır. NumPy'nin C++'a tam yetişememesinin nedeni, her iterasyonda N×K "
        "boyutlu birkaç geçici dizi oluşturup belleğe yazması ve okumasıdır. C++ ise her mesafeyi hesaplayıp hemen "
        "kullanır, ara sonucu belleğe yazmaz.")
    max_cv = float(C.s[C.s.experiment == "main"].fit_cv_pct.max())
    if max_cv > 15:
        R.p("Küçük N değerlerinde (özellikle C++'ta birkaç milisaniyelik ölçümlerde) bazı tekrarlarda belirgin sapmalar "
            "görülmektedir. Bu, " + ("paylaşımlı ortamdaki" if on_cloud else "bilgisayarda arka planda çalışan diğer "
            "işlemlerin neden olduğu") + " anlık yük dalgalanmalarından kaynaklanır ve oranların N'ye göre "
            "düzensiz görünmesinin nedenidir; büyük N'de bağıl sapma küçüktür. Tüm tekrarlar Ek D ve Ek E'de verilmiştir.")
    else:
        R.p(f"Ana deneydeki tüm ölçümlerde standart sapma ortalamanın %{tr(max_cv, 0)}'inden küçüktür; yani üç tekrar "
            "birbirine yakındır ve ölçümler tutarlıdır. Oranların N'ye göre küçük dalgalanmalar göstermesi, özellikle "
            "C++'taki milisaniyelik ölçümlerin anlık yük değişimlerine duyarlı olmasındandır. Tüm tekrarlar Ek D ve Ek E'de "
            "verilmiştir.")

    # --- 4.5 Ölçeklenebilirlik
    R.h2("4.5 Ölçeklenebilirlik")
    sc_rows = []
    for c, h in cfgs:
        sc_rows.append([h, tr(slopes[c], 3), tr(float(C.sc.loc[c, "time_ratio_500k_over_10k"]), 1) + "×",
                        tr(float(C.sc.loc[c, "ns_per_distance_10k"]), 1), tr(nsd[c], 1),
                        tr(float(C.sc.loc[c, "loglog_slope_peak_rss"]), 2)])
    R.table(["Yapılandırma", "Log-log eğim (süre)", f"Süre oranı {tri(NMAX)}/{tri(NMIN)}",
             f"ns/mesafe ({tri(NMIN)})", f"ns/mesafe ({tri(NMAX)})", "Log-log eğim (tepe bellek)"], sc_rows,
            [3.4, 2.4, 2.6, 2.5, 2.5, 2.6], caption=f"Ölçeklenebilirlik ölçütleri (N {tri(NMAX // NMIN)} kat arttığında). "
            "Eğim, log(süre) = a + b·log(N) doğrusunun b katsayısıdır; b ≈ 1 doğrusal büyüme anlamına gelir.",
            font_size=8.5)
    R.figure(os.path.join(FIG, "loglog_olceklenebilirlik.png"), 12.5,
             "Log-log ölçekte kümeleme süresi; kesikli çizgi eğimi 1 olan (O(N)) referans doğrudur.")
    R.p(f"Tüm yapılandırmalarda log-log eğim {tr(min(slopes.values()), 2)}–{tr(max(slopes.values()), 2)} aralığındadır; "
        "yani süre, kuramsal karmaşıklıkla (Bölüm 2.6) uyumlu olarak N ile doğrusal artmaktadır ve iki dil de aynı "
        "biçimde ölçeklenmektedir. Dil, eğimi değil eğrinin **seviyesini** (sabit çarpanı) belirlemektedir: log-log "
        "grafikte çizgiler birbirine paraleldir." +
        ((" NumPy'nin eğimi 1'in biraz üzerindedir; mesafe başına süresi "
          f"{tr(float(C.sc.loc['py_numpy', 'ns_per_distance_10k']), 1)} ns'den {tr(nsd['py_numpy'], 1)} ns'ye çıkmaktadır. "
          "Bunun olası nedeni, büyük N'de N×K'lık geçici dizilerin önbelleğe sığmaması ve her iterasyonda yeniden ayrılan "
          "büyük bellek bloklarının sayfa hatalarına (page fault) yol açmasıdır." +
          (" NumPy'nin çekirdek (sys) CPU süresinin diğerlerinden yüksek olması da bunu desteklemektedir (Bölüm 4.7)."
           if max_sys_cfg == "py_numpy" else ""))
         if slopes["py_numpy"] > 1.03 else ""))

    # --- 4.6 Bellek
    R.h2("4.6 Bellek Kullanımı")
    rows = [[tri(n)] + [f"{tr(g(c, n, 'peak_rss_mb'), 1)} ± {tr(g(c, n, 'peak_rss_mb', 'std'), 2)}" for c, _ in cfgs] for n in S]
    R.table(["N"] + [h for _, h in cfgs], rows, [1.8, 2.84, 2.84, 2.84, 2.84, 2.84],
            caption=f"Süreç başına tepe bellek (peak RSS) [MB], {C.reps} tekrar ortalaması ± standart sapma.", font_size=8.5)
    R.figure(os.path.join(FIG, "bellek_vs_N.png"), 12.5, "Tepe bellek kullanımının nokta sayısına göre değişimi.")
    bp_rows = [
        ["C++ (std::vector<Point>)", f"{sizeof_pt} (sizeof)", tr(bpp["cpp_O2"], 1), tr(base["cpp_O2"], 1)],
        ["Python saf (Point)", tr(tm_oop, 1), tr(bpp["py_oop"], 1), tr(base["py_oop"], 1)],
        ["Python __slots__", tr(tm_sl, 1), tr(bpp["py_slots"], 1), tr(base["py_slots"], 1)],
        ["Python + NumPy", tr(tm_np, 1), tr(bpp["py_numpy"], 1), tr(base["py_numpy"], 1)],
    ]
    R.table(["Yapılandırma", "Veri yapısı [B/nokta]", "Tepe bellek eğimi [B/nokta]", "Sabit taban [MB]"], bp_rows,
            [5.0, 3.6, 3.9, 3.5], caption=f"Nokta başına bellek. Veri yapısı sütunu Python'da tracemalloc ile "
            f"(N = {tri(NMAX)}), C++'ta sizeof ile ölçülmüştür. Eğim ve taban, tepe belleğin N'ye göre doğrusal "
            "regresyonundan (tepe bellek ≈ taban + eğim·N) hesaplanmıştır.", font_size=8.5)
    R.figure(os.path.join(FIG, "nokta_basina_bellek.png"), 13.5, "Nokta başına bellek: veri yapısının kendisi ve "
             "tepe belleğin N'ye göre eğimi.")
    R.p("**Yorum:**", space_after=2)
    R.bullets([
        (f"**C++:** Bir Point {sizeof_pt} bayttır (8 + 8 + 4 bayt ve 4 bayt hizalama dolgusu). Tepe bellek eğiminin "
         f"bunun yaklaşık {tr(bpp['cpp_O2'] / sizeof_pt, 1)} katı ({tr(bpp['cpp_O2'], 1)} B) çıkmasının nedeni "
         "std::vector'ün büyüme stratejisidir: kapasite dolduğunda vektör yaklaşık iki katı büyüklükte yeni bir alan "
         f"ayırır, elemanları taşır, sonra eskisini bırakır. N = {tri(NMAX)} için kapasite {tri(cap_max)} elemandır ve "
         "taşıma anında eski ve yeni alan aynı anda bellektedir. Nokta sayısı önceden bilinseydi reserve() ile bu tepe "
         "azaltılabilirdi. -O0 ve -O2 aynı belleği kullanır; optimizasyon veri yerleşimini değiştirmez."
         if bpp["cpp_O2"] / sizeof_pt >= 1.4 else
         f"**C++:** Bir Point {sizeof_pt} bayttır (8 + 8 + 4 bayt ve 4 bayt hizalama dolgusu). Tepe belleğin N'ye göre "
         f"eğimi ({tr(bpp['cpp_O2'], 1)} B/nokta) bu değere çok yakındır; yani C++'ta bellek neredeyse yalnızca verinin "
         f"kendisi kadar artar. std::vector, N = {tri(NMAX)} için {tri(cap_max)} elemanlık kapasite ayırmıştır; büyüme "
         "sırasında eski ve yeni alanın kısa süreliğine birlikte bulunmasının tepe belleğe etkisi bu ölçümde belirgin "
         "değildir." + (f" (Bulut ortamındaki ön ölçümde bu eğim {tr(cloud_bpp, 1)} B/nokta bulunmuştu; fark, işletim "
                        "sistemi ve bellek ayırıcı sürümlerinin büyük bellek bloklarını farklı yönetmesinden kaynaklanıyor "
                        "olabilir.)" if cloud_bpp else "") +
         " -O0 ve -O2 aynı belleği kullanır; optimizasyon veri yerleşimini değiştirmez."),
        f"**Saf Python:** Bir nokta tracemalloc'a göre yaklaşık {tr(tm_oop, 0)} bayttır. Bunun {2 * C.obj['getsizeof_float']} "
        f"baytı iki ayrı float nesnesi ({C.obj['getsizeof_float']} + {C.obj['getsizeof_float']}), "
        f"{C.obj['getsizeof_list_pointer']} baytı listedeki işaretçidir. Kalan yaklaşık "
        f"{tr(tm_oop - 2 * C.obj['getsizeof_float'] - C.obj['getsizeof_list_pointer'], 0)} bayt Point nesnesinin kendisi ve "
        "özniteliklerini tutan yapıdır (nesne başlığı, tip işaretçisi, referans sayacı, çöp toplayıcı başlığı ve "
        + ("öznitelik değerleri" if py_adaptive else "her nesneye ait öznitelik sözlüğü (__dict__)") + "). Küme "
        "indeksi (0–7) küçük tamsayı olduğundan Python'un önceden oluşturduğu ortak nesneleri kullanır ve ek yer "
        f"tutmaz. Sonuç olarak aynı veri C++'a göre yaklaşık {tr(tm_oop / sizeof_pt, 1)} kat yer kaplar. Tepe "
        f"bellekte ise taban (yorumlayıcının kendisi) yaklaşık {tr(base['py_oop'], 0)} MB'dir; C++'ta bu değer "
        f"{tr(base['cpp_O2'], 0)} MB'dir.",
        f"**__slots__:** Öznitelik sözlüğü yerine sabit yuvalar kullanıldığında nokta başına bellek {tr(tm_oop, 0)} "
        f"bayttan {tr(tm_sl, 0)} bayta iner (%{tr(100 * (tm_oop - tm_sl) / tm_oop, 0)} azalma) [10]. N = {tri(NMAX)}'de "
        f"tepe bellek {tr(rss['py_oop'], 1)} MB'den {tr(rss['py_slots'], 1)} MB'ye düşer. " +
        (f"Kümeleme süresi ise neredeyse değişmez ({fs(t_py)} s'ye karşı {fs(t_sl)} s)."
         if abs(t_sl / t_py - 1) < 0.03 else
         f"Kümeleme süresi {fs(t_py)} s'den {fs(t_sl)} s'ye {'iner' if t_sl < t_py else 'çıkar'} "
         f"(%{tr(abs(1 - t_sl / t_py) * 100, 0)}); yani __slots__'un asıl kazancı bellektedir.") +
        (" Güncel CPython sürümlerinde normal sınıfların öznitelikleri de sıkıştırılmış biçimde saklandığından "
         "__slots__'un hız etkisi küçüktür." if py_adaptive else ""),
        f"**NumPy:** Veri yapısı en küçüğüdür: N×2'lik float64 dizisi nokta başına 16 bayt tutar (ölçülen "
        f"{tr(tm_np, 1)} B). Ancak tepe bellek eğimi **{tr(bpp['py_numpy'], 0)} B/nokta** ile en yüksektir; çünkü her "
        f"iterasyonda N×K boyutunda birden fazla geçici dizi (dx, dy, kareleri, toplam, karekök; her biri nokta başına "
        f"K·8 = {K * 8} bayt) aynı anda bellektedir. N = {tri(NMAX)}'de NumPy {tr(rss['py_numpy'], 0)} MB, saf Python "
        f"{tr(rss['py_oop'], 0)} MB, C++ {tr(rss['cpp_O2'], 0)} MB kullanmıştır. NumPy hızı bellekle satın almaktadır. "
        "Daha büyük veride bu diziler parçalar halinde (chunk) işlenerek bellek sınırlanabilir.",
    ])

    # --- 4.7 CPU
    R.h2("4.7 İşlemci Kullanımı")
    cpu_rows = []
    for c, h in cfgs:
        cpu_rows.append([h, fs(g(c, NMAX, "user_s")), fs(g(c, NMAX, "sys_s")), fs(g(c, NMAX, "wall_s")),
                         pct(g(c, NMAX, "cpu_pct"), 1)])
    R.table(["Yapılandırma", "Kullanıcı CPU [s]", "Çekirdek CPU [s]", "Duvar saati [s]", "CPU kullanımı"], cpu_rows,
            [4.4, 2.9, 2.9, 2.9, 2.9], caption=f"Sürecin tamamı için CPU süreleri (N = {tri(NMAX)}, {C.reps} tekrar "
            "ortalaması). CPU kullanımı = (user + sys) / duvar saati.", font_size=8.5)
    R.figure(os.path.join(FIG, "cpu_kullanimi.png"), 13.5, f"Kullanıcı ve çekirdek CPU süreleri (N = {tri(NMAX)}).")
    non_np = C.s[C.s.config != "py_numpy"].cpu_pct_mean
    np_cpu = C.s[C.s.config == "py_numpy"].cpu_pct_mean
    if np_cpu.max() <= 110:
        cpu_txt = (f"Tüm yapılandırmalarda CPU kullanımı %{tr(float(C.s.cpu_pct_mean.min()), 0)}–"
                   f"%{tr(float(C.s.cpu_pct_mean.max()), 0)} aralığındadır, yani programlar tek bir çekirdeği tam olarak "
                   "kullanmaktadır. Hiçbir sürüm çok iş parçacıklı değildir; deney makinesinin "
                   f"{sy.get('cpu_logical_cores', '')} çekirdeğinden yalnızca biri kullanılmıştır. ")
    else:
        cpu_txt = (f"C++ ve saf Python sürümlerinde CPU kullanımı %{tr(float(non_np.min()), 0)}–%{tr(float(non_np.max()), 0)} "
                   "aralığındadır, yani bu programlar tek bir çekirdeği tam olarak kullanmaktadır. NumPy sürümünde ise "
                   f"oran %{tr(float(np_cpu.min()), 0)}–%{tr(float(np_cpu.max()), 0)} arasındadır ve özellikle kısa süren "
                   "küçük N ölçümlerinde %100'ü aşmaktadır. Bunun nedeni, NumPy'nin kullandığı OpenBLAS kütüphanesinin "
                   "başlattığı yardımcı iş parçacıklarıdır: OpenBLAS iş parçacığı sayısı 1'e sabitlendiğinde "
                   "(OPENBLAS_NUM_THREADS=1) bu fazlalığın kaybolduğu ayrıca kontrol edilmiştir. Kümeleme hesabının "
                   "kendisi tek iş parçacığında çalışır; bizim kodumuzda hiçbir sürüm çok iş parçacıklı değildir. ")
    R.p(cpu_txt +
        "Sürenin neredeyse tamamı kullanıcı modunda geçmektedir. Bu sonuç, farkın disk ya da işletim sistemi "
        "beklemelerinden değil, doğrudan hesaplamanın kendisinden kaynaklandığını gösterir. " +
        (f"Çekirdek (sys) süresi en yüksek olan sürüm NumPy'dir ({fs(g('py_numpy', NMAX, 'sys_s'))} s); bu, büyük geçici "
         "dizilerin ayrılması sırasında oluşan sayfa hatalarıyla uyumludur. " if max_sys_cfg == "py_numpy" else "") +
        "Python'un iş parçacıklarının global yorumlayıcı kilidi (GIL) "
        "nedeniyle saf Python kodunu paralel çalıştıramaması da çok çekirdekli bir genişletmede C++ lehine ek bir fark "
        "yaratacaktır (bu çalışmada ölçülmemiştir).")

    # --- 4.8 Okuma
    R.h2("4.8 Dosya Okuma Süresi")
    rcfg = [("cpp_O2", "C++ -O2"), ("py_oop", "Python (saf)"), ("py_slots", "Python __slots__"), ("py_numpy", "Python+NumPy")]
    rows = [[tri(n)] + [pm(g(c, n, "read_s"), g(c, n, "read_s", "std")) for c, _ in rcfg] for n in S]
    R.table(["N"] + [h for _, h in rcfg], rows, [2.2, 3.45, 3.45, 3.45, 3.45],
            caption="CSV dosyasını okuma ve veri yapısını oluşturma süresi [s] (ortalama ± std).", font_size=8.5)
    R.figure(os.path.join(FIG, "okuma_suresi.png"), 12, "CSV okuma süresinin nokta sayısına göre değişimi.")
    rd_np, rd_cpp, rd_py = g("py_numpy", NMAX, "read_s"), g("cpp_O2", NMAX, "read_s"), g("py_oop", NMAX, "read_s")
    faster = "daha hızlıdır" if rd_np < rd_cpp else "daha yavaştır"
    R.p(f"Saf Python, dosyayı C++'tan {tr(rd_py / rd_cpp, 1)} kat yavaş okumaktadır (N = {tri(NMAX)}). Fark kümeleme "
        "süresindeki farktan çok daha küçüktür, çünkü satır bölme ve metni sayıya çevirme işleri Python'da da C ile "
        "yazılmış yerleşik fonksiyonlarda (str.split, float) yapılır. Asıl Python maliyeti nokta başına bir Point "
        "nesnesi oluşturmaktır. "
        f"NumPy'nin np.loadtxt fonksiyonu ise ({fs(rd_np)} s) bizim C++ okuyucumuzdan ({fs(rd_cpp)} s) {faster}. "
        "Bizim C++ kodumuz her satır için std::getline ile yeni bir std::string oluşturup std::strtod çağırır; "
        "NumPy'nin C ile yazılmış ayrıştırıcısı ise doğrudan diziye yazar. " + ("" if rd_np >= rd_cpp else
        "Bu sonuç, \"C++ her zaman daha hızlıdır\" "
        "genellemesinin doğru olmadığını gösterir: iyi optimize edilmiş bir kütüphane, sıradan bir C++ kodundan hızlı "
        "olabilir."))

    # --- 4.9 Derleme
    R.h2("4.9 Derleme ve Başlatma Süresi")
    c_rows = []
    for lang, step, nm in [("cpp", "g++ -O0 derleme", "C++: g++ -O0 ile tüm programın derlenmesi"),
                           ("cpp", "g++ -O2 derleme", "C++: g++ -O2 ile tüm programın derlenmesi"),
                           ("python", "yorumlayıcı başlatma", "Python: yorumlayıcının boş başlatılması"),
                           ("python", "bytecode derleme (compileall -f)", "Python: paketin bytecode'a derlenmesi"),
                           ("python", "paket import (kmeans_py)", "Python: başlatma + kmeans_py içe aktarma"),
                           ("python", "NumPy import", "Python: başlatma + NumPy içe aktarma")]:
        c_rows.append([nm, pm(C.cmp(lang, step), C.cmp(lang, step, "wall_s_std")), fs(C.cmp(lang, step, "cpu_s_mean"))])
    R.table(["Adım", "Duvar saati [s]", "CPU [s]"], c_rows, [9.0, 3.8, 3.2],
            caption="Derleme ve başlatma süreleri (3 tekrar ortalaması ± std).", font_size=8.5)
    R.figure(os.path.join(FIG, "derleme_sureleri.png"), 13.5, "Derleme ve başlatma süreleri.")
    tc2 = C.cmp("cpp", "g++ -O2 derleme")
    w_py_small, w_cpp_small = g("py_oop", NMIN, "wall_s"), g("cpp_O2", NMIN, "wall_s")
    R.p(f"C++ programının -O2 ile derlenmesi {fs(tc2)} s, -O0 ile {fs(C.cmp('cpp', 'g++ -O0 derleme'))} s sürmüştür; "
        "optimizasyon derleme süresini artırmaktadır. Python'da ayrı bir derleme adımı yoktur: paketin bytecode'a "
        f"derlenmesi {fs(C.cmp('python', 'bytecode derleme (compileall -f)'))} s'dir ve bu iş ilk çalıştırmada otomatik "
        "yapılıp önbelleğe yazılır. Bu fark **geliştirme döngüsünü** doğrudan etkiler. Örneğin N = "
        f"{tri(NMIN)} için kodda bir değişiklik yapıp sonucu görmek Python'da yaklaşık {fs(w_py_small)} s sürer. C++'ta "
        f"ise önce {fs(tc2)} s derleme, ardından {fs(w_cpp_small)} s çalıştırma gerekir. " +
        ("Küçük veride ve sık değişen kodda Python sonuca daha hızlı ulaşır; " if w_py_small < tc2 + w_cpp_small else
         "Bu bilgisayarda küçük veride bile toplam süre C++ lehinedir; ") +
        "büyük veride ise C++'ın çalışma süresi avantajı derleme maliyetini kat kat aşar. Proje büyüdükçe C++ derleme "
        f"süreleri de büyür; bu çalışmadaki küçük program için bile derleme, Python'un yorumlayıcı başlatma süresinin "
        f"yaklaşık {tr(tc2 / C.cmp('python', 'yorumlayıcı başlatma'), 0)} katıdır.")

    # --- 4.10 Sanal çağrı
    R.h2("4.10 Ek Deney: Sanal Fonksiyon Çağrısının Maliyeti")
    R.p("Dinamik çok biçimliliğin bedelini ölçmek için C++'ta aynı algoritmanın iki varyantı daha yazılmıştır "
        "(DispatchVariants.hpp): (i) **şablon (template)**: metrik tipi derleme zamanında şablon parametresi olarak "
        "verilir ve nesne değer olarak tutulur, böylece çağrı statik olarak bağlanır (vtable yok); (ii) **doğrudan**: "
        "Öklid formülü döngünün içine elle yazılmıştır, hiç fonksiyon çağrısı yoktur. Python'da ise metot çağrısı yerine "
        "formülün döngüye gömüldüğü bir varyant (kmeans_inlined.py) ölçülmüştür. Tüm varyantlar bit düzeyinde aynı "
        "sonucu üretmiştir.")
    raw = C.raw
    mn = lambda cfg, n, exp, metric="euclidean": float(raw[(raw.config == cfg) & (raw.n == n) & (raw.experiment == exp) & (raw.metric == metric)].fit_s.min())  # noqa: E501,E731
    for opt in ["O2", "O0"]:
        rows = []
        for n in S:
            v_m, v_s = g(f"cpp_{opt}", n), g(f"cpp_{opt}", n, stat="std")
            t_m, t_s = g(f"cpp_{opt}_template", n, exp="dispatch"), g(f"cpp_{opt}_template", n, stat="std", exp="dispatch")
            d_m, d_s = g(f"cpp_{opt}_direct", n, exp="dispatch"), g(f"cpp_{opt}_direct", n, stat="std", exp="dispatch")
            r_mean = v_m / t_m
            r_min = mn(f"cpp_{opt}", n, "main") / mn(f"cpp_{opt}_template", n, "dispatch")
            rows.append([tri(n), pm(v_m, v_s), pm(t_m, t_s), pm(d_m, d_s), tr(r_mean, 2) + "×", tr(r_min, 2) + "×"])
        R.table(["N", "Sanal (virtual)", "Şablon (template)", "Doğrudan formül", "Sanal/Şablon (ort.)",
                 "Sanal/Şablon (en küçük)"], rows, [1.7, 3.0, 3.0, 3.0, 2.65, 2.65],
                caption=f"C++ g++ -{opt}: mesafe çağrısının biçimine göre kümeleme süresi [s] (ortalama ± std). Son "
                        "sütun, üç tekrarın en küçük değerlerinin oranıdır (anlık yük sapmalarından en az etkilenen tahmin).",
                font_size=8)
    py_rows = []
    for n in S:
        a, b = g("py_oop", n), g("py_inline", n, exp="dispatch")
        py_rows.append([tri(n), pm(a, g("py_oop", n, stat="std")), pm(b, g("py_inline", n, stat="std", exp="dispatch")),
                        tr(a / b, 2) + "×", tr(mn("py_oop", n, "main") / mn("py_inline", n, "dispatch"), 2) + "×"])
    R.table(["N", "Metot çağrısı", "Formül döngüde", "Oran (ort.)", "Oran (en küçük)"], py_rows,
            [2.0, 4.2, 4.2, 2.8, 2.8], caption="Saf Python: metric.distance() çağrısı ile formülün döngüye gömülmesi [s].",
            font_size=8.5)
    R.figure(os.path.join(FIG, "sanal_cagri_maliyeti.png"), 16, f"Çağrı biçiminin etkisi (N = {tri(NMAX)}): (a) C++ "
             "-O2 ve -O0, (b) saf Python.")
    o2_min = [mn("cpp_O2", n, "main") / mn("cpp_O2_template", n, "dispatch") for n in S]
    o0_min = [mn("cpp_O0", n, "main") / mn("cpp_O0_template", n, "dispatch") for n in S]
    cloud_o2, cloud_gxx = None, ""
    _cr = os.path.join(ROOT, "results_bulut_yedek", "raw_results.csv")
    if not on_cloud and os.path.exists(_cr):
        cr = pd.read_csv(_cr)
        _m = lambda cfg, n, exp: float(cr[(cr.config == cfg) & (cr.n == n) & (cr.experiment == exp) & (cr.metric == "euclidean")].fit_s.min())  # noqa: E501,E731
        cloud_o2 = [_m("cpp_O2", n, "main") / _m("cpp_O2_template", n, "dispatch") for n in S]
        _cs = json.load(open(os.path.join(ROOT, "results_bulut_yedek", "system_info.json"), encoding="utf-8"))
        cloud_gxx = _cs.get("cxx_version", "").split()[-1]
    o0_direct_slower = g("cpp_O0_direct", NMAX, exp="dispatch") > g("cpp_O0_template", NMAX, exp="dispatch") * 1.02
    py_ratio = [g("py_oop", n) / g("py_inline", n, exp="dispatch") for n in S]
    tmpl_ns = [g("cpp_O2_template", n, exp="dispatch") * 1e9 / (n * K * ITERS) for n in S]
    R.p("**Yorum:**", space_after=2)
    R.bullets([
        (f"**-O2:** En küçük değerler esas alındığında sanal çağrı, şablon sürümünden %{tr(100 * (min(o2_min) - 1), 0)}–"
         f"%{tr(100 * (max(o2_min) - 1), 0)} daha yavaştır. " +
         ("Ortalamalarda bazı N'lerde daha büyük farklar görülmesi, milisaniyelik ölçümlerdeki tekil sapmalardan "
          "kaynaklanır (std sütunu). Bu küçük fark, Driesen ve Hölzle'nin [8] gerçek C++ programlarında ölçtüğü doğrudan "
          "sanal çağrı maliyetiyle aynı büyüklüktedir. Modern işlemcilerin dal tahmini, aynı adrese giden dolaylı çağrıyı "
          "çok iyi tahmin eder; asıl kayıp, derleyicinin sanal fonksiyonu satır içine alamamasıdır. "
          if max(o2_min) < 1.12 else
          "Bu fark, Driesen ve Hölzle'nin [8] gerçek C++ programları için raporladığı ortalama doğrudan sanal çağrı "
          "maliyetinden belirgin biçimde büyüktür. Bunun nedeni, bizim uygulamamızda çağrılan fonksiyonun çok küçük "
          "olması (birkaç aritmetik işlem ve bir karekök) ve bu yüzden çağrı yükünün toplam süredeki payının yüksek "
          "olmasıdır. Dolaylı çağrının kendisinden çok, derleyicinin sanal fonksiyonu satır içine alamaması ve bu yüzden "
          "döngü düzeyindeki iyileştirmeleri yapamaması maliyet yaratır. " +
          (f"Bulut ortamındaki ön ölçümde (farklı işlemci ve g++ {cloud_gxx}) aynı fark yalnızca "
           f"%{tr(100 * (min(cloud_o2) - 1), 0)}–%{tr(100 * (max(cloud_o2) - 1), 0)} bulunmuştu; sanal çağrının bedeli "
           "işlemciye ve derleyici sürümüne bağlıdır. " if cloud_o2 else "")) +
         "Şablon sürümünde derleyici karekök (sqrtsd) komutunu doğrudan döngüye yerleştirmiştir" +
         ("; \"doğrudan formül\" sürümü de şablonla aynı süreyi verir. Yani -O2'de şablon, elle yazılmış koda eşdeğer "
          "kod üretir." if abs(g("cpp_O2_direct", NMAX, exp="dispatch") / g("cpp_O2_template", NMAX, exp="dispatch") - 1)
          < 0.05 else ".")),
        f"**-O0:** Sanal çağrı şablondan {tr(min(o0_min), 2)}–{tr(max(o0_min), 2)} kat yavaştır. Optimizasyon "
        "kapalıyken hiçbir fonksiyon satır içine alınmaz; std::vector::operator[] ve centroid() gibi küçük erişim "
        "fonksiyonları bile gerçek çağrıya dönüşür." + (" Bu nedenle -O0'da \"doğrudan formül\" sürümü şablondan biraz "
        "yavaştır: formülde clusters_[j].centroid() iki kez çağrılır, şablon sürümünde ise bir kez çağrılıp referans "
        "geçirilir." if o0_direct_slower else ""),
        f"**Python:** Metot çağrısını tamamen kaldırmak süreyi yalnızca %{tr(100 * (1 - 1 / min(py_ratio)), 0)}–"
        f"%{tr(100 * (1 - 1 / max(py_ratio)), 0)} kısaltmıştır. Formül döngüye gömülse bile saf Python, C++ -O2'den "
        f"{tr(g('py_inline', NMAX, exp='dispatch') / t_cpp, 0)} kat yavaştır. Python'daki yavaşlığın asıl kaynağı çağrı "
        "mekanizması değil, her bir aritmetik işlemin ve öznitelik erişiminin yorumlanması ve her ara sonucun nesne "
        "olmasıdır. C++'ta soyutlamanın (sanal çağrı) bedeli " +
        (f"-O2'de %{tr(100 * (min(o2_min) - 1), 0)}–%{tr(100 * (max(o2_min) - 1), 0)} iken" ) +
        " Python'da hesaplamanın kendisi pahalıdır.",
    ])
    if tmpl_ns[-1] > tmpl_ns[-2] * 1.1:
        R.p(f"N = {tri(NMAX)}'de şablon sürümünün mesafe başına süresi {tr(tmpl_ns[-2], 2)} ns'den {tr(tmpl_ns[-1], 2)} "
            f"ns'ye çıkmaktadır. Bu noktada veri ({tr(NMAX * sizeof_pt / 2**20, 1)} MB) {sy.get('cache_l2', 'L2')} "
            "boyutundaki L2 önbelleğine sığmamaktadır. Bellek erişim gecikmesi süreye eklendiğinden sanal çağrının "
            "görece payı küçülmektedir (olası açıklama).")

    # --- 4.11 Manhattan
    R.h2("4.11 Ek Deney: Manhattan Mesafesi")
    mh = C.mh
    m_rows = []
    names = {"cpp_O2": "C++ -O2 (sanal)", "cpp_O2_template": "C++ -O2 (şablon)", "py_oop": "Python (saf)",
             "py_numpy": "Python+NumPy"}
    for n in [S[-2], S[-1]]:
        for c in ["cpp_O2", "cpp_O2_template", "py_oop", "py_numpy"]:
            r = mh[(mh.n == n) & (mh.config == c)].iloc[0]
            m_rows.append([tri(n), names[c], fs(r.euclidean_fit_s), pm(r.manhattan_fit_s, r.manhattan_std),
                           tr(r.manhattan_over_euclidean, 2)])
    R.table(["N", "Yapılandırma", "Öklid [s]", "Manhattan [s]", "Manhattan / Öklid"], m_rows,
            [2.0, 4.0, 2.8, 4.0, 3.2], caption="Mesafe metriğinin kümeleme süresine etkisi (ortalama; tüm N değerleri Ek D'de).",
            align=["l", "l", "r", "r", "r"], font_size=8.5)
    R.figure(os.path.join(FIG, "manhattan_oklid.png"), 14.5, f"Öklid ve Manhattan mesafeleriyle kümeleme süresi (N = {tri(NMAX)}).")
    mt = mh[mh.config == "cpp_O2_template"].manhattan_over_euclidean
    mp = mh[mh.config == "py_oop"].manhattan_over_euclidean
    R.p("Manhattan mesafesi karekök gerektirmediği için daha ucuzdur ve iki metrikle bulunan kümeler aynı veride de "
        "farklı olabilir; bu nedenle bu deney yalnızca süre açısından yorumlanmıştır. Farkın görünürlüğü dile ve çağrı "
        f"biçimine bağlıdır. C++ şablon sürümünde Manhattan, Öklid süresinin {tr(float(mt.min()), 2)}–{tr(float(mt.max()), 2)} "
        "katına iner: mesafe fonksiyonu satır içine alındığından hesaplamanın kendisi toplam sürenin büyük kısmını "
        "oluşturur ve sqrt'nin kalkması hemen hissedilir. " +
        ("Sanal çağrılı sürümde kazanç daha düzensiz ve küçüktür, çünkü süre içinde çağrı yükünün payı artar. "
         if float(mh[mh.config == "cpp_O2"].manhattan_over_euclidean.min()) > float(mt.max()) else "") +
        "Saf Python'da oran "
        f"{tr(float(mp.min()), 2)}–{tr(float(mp.max()), 2)} aralığındadır: karekökün maliyeti, yorumlayıcının her işlem "
        "için harcadığı sabit maliyetin yanında küçük kalır. Bu sonuç, Python'da \"daha ucuz formül\" seçmenin "
        "C++'taki kadar fark yaratmadığını göstermektedir.")

    # --- 4.12 Genel değerlendirme
    R.h2("4.12 Geçerlilik ve Sınırlılıklar")
    R.bullets([
        ("Ölçümler tek bir makinede ve paylaşımlı bir bulut sanal makinesinde yapılmıştır; farklı donanımda mutlak süreler "
         "değişir. Oranların ve eğilimlerin benzer olması beklenir, ancak bu çalışmada doğrulanmamıştır."
         if on_cloud else
         "Ölçümler tek bir bilgisayarda yapılmıştır; farklı donanımda mutlak süreler değişir."
         + (f" Aynı deneyin bulut ortamındaki ön ölçümünde saf Python / C++ -O2 süre oranı "
            f"{tr(float(cloud_prev.py_oop_over_cpp_O2.min()), 0)}–{tr(float(cloud_prev.py_oop_over_cpp_O2.max()), 0)}, "
            f"NumPy / C++ -O2 oranı {tr(float(cloud_prev.py_numpy_over_cpp_O2.min()), 1)}–"
            f"{tr(float(cloud_prev.py_numpy_over_cpp_O2.max()), 1)} bulunmuştu; bu bilgisayardaki değerler "
            f"{tr(r_py[0], 0)}–{tr(r_py[1], 0)} ve {tr(r_np[0], 1)}–{tr(r_np[1], 1)}'dir."
            + (f" Saf Python oranındaki farkın önemli bir nedeni Python sürümüdür: bulutta CPython {cloud_pyv} "
               f"(3.11 ile gelen uyarlanabilir yorumlayıcıyla [9]), bu bilgisayarda CPython {C.sys.get('python_version')} "
               "kullanılmıştır." if cloud_pyv and cloud_pyv != C.sys.get("python_version") else "")
            if cloud_prev is not None else "")
         + (" Ölçümler sanal makine içinde yapıldığından sanallaştırma katmanının küçük bir ek yükü olabilir; bu yük "
            "karşılaştırılan tüm sürümler için aynı ortamda geçerlidir." if in_vm else "")),
        f"Her ölçüm {C.reps} kez tekrarlanmıştır (ödev şartı). Milisaniye düzeyindeki ölçümlerde tek bir sapan değer "
        "ortalamayı belirgin biçimde etkileyebilmektedir; bu nedenle küçük farkların yorumunda en küçük değer de "
        "kullanılmıştır.",
        "Her dil için tek bir gerçekleştirim vardır; farklı programcılar farklı sonuçlar elde edebilir [3]. C++ kodu "
        "-march=native veya profil yönlendirmeli optimizasyon gibi ek ayarlar kullanmamaktadır; Python ise PyPy veya "
        "Cython gibi alternatifler yerine standart CPython ile çalıştırılmıştır.",
        "Bütün sürümler tek iş parçacıklıdır; çok çekirdekli paralellik karşılaştırma dışında bırakılmıştır.",
    ])

    # =================================================================== 5. SONUÇ
    R.h1("5. SONUÇ")
    R.h2("5.1 Bulguların Özeti")
    R.bullets([
        f"İki dil aynı veride bit düzeyinde aynı sonucu üretmiştir; karşılaştırma aynı işin karşılaştırmasıdır.",
        f"**Süre:** Saf Python, C++ -O2'den {tr(r_py[0], 0)}–{tr(r_py[1], 0)} kat yavaştır (N = {tri(NMAX)}: "
        f"{fs(t_py)} s / {fs(t_cpp)} s). NumPy ile fark {tr(r_np[0], 1)}–{tr(r_np[1], 1)} kata iner.",
        f"**Optimizasyon:** C++'ta -O0 ile -O2 arasında {tr(r_o0[0], 1)}–{tr(r_o0[1], 1)} kat fark vardır.",
        f"**Ölçeklenebilirlik:** İki dilde de süre N ile doğrusal artar (log-log eğim ≈ 1). Dil, eğrinin eğimini değil "
        "seviyesini belirler.",
        f"**Bellek:** N = {tri(NMAX)}'de tepe bellek C++ {tr(rss['cpp_O2'], 0)} MB, saf Python {tr(rss['py_oop'], 0)} MB, "
        f"__slots__ {tr(rss['py_slots'], 0)} MB, NumPy {tr(rss['py_numpy'], 0)} MB'dir. Nokta başına veri yapısı C++'ta "
        f"{sizeof_pt} B, Python'da {tr(tm_oop, 0)} B'dır.",
        f"**Soyutlamanın bedeli:** C++'ta sanal çağrı -O2'de %{tr(100 * (min(o2_min) - 1), 0)}–"
        f"%{tr(100 * (max(o2_min) - 1), 0)}, -O0'da {tr(min(o0_min), 1)}–{tr(max(o0_min), 1)} "
        f"kat maliyet getirir. Python'da metot çağrısını kaldırmak süreyi yalnızca %{tr(100 * (1 - 1 / min(py_ratio)), 0)}–"
        f"%{tr(100 * (1 - 1 / max(py_ratio)), 0)} kısaltır.",
        f"**Geliştirme döngüsü:** C++ derlemesi {fs(tc2)} s sürerken Python {fs(C.cmp('python', 'yorumlayıcı başlatma'))} s'de "
        f"başlar. Aynı sınıf yapısı Python'da %{tr(100 * (cc - pc) / cc, 0)} daha az kod satırıyla yazılmıştır.",
    ])
    R.h2("5.2 Hangi Durumda Hangi Dil Tercih Edilmeli?")
    R.table(["Gereksinim", "Önerilen", "Bu çalışmadaki dayanak"], [
        ["Hesaplama yoğun, kendine özgü (kütüphanede hazır olmayan) algoritmalar; çalışma süresinin kritik olduğu sistemler",
         "C++ (-O2)", f"Saf Python'dan {tr(r_py[0], 0)}–{tr(r_py[1], 0)} kat, NumPy'den {tr(r_np[0], 1)}–{tr(r_np[1], 1)} kat hızlı"],
        ["Sınırlı bellek (gömülü sistem, mobil) veya bellek sınırına yakın çok büyük veri", "C++",
         f"Tepe bellek {tr(rss['cpp_O2'], 0)} MB'ye karşı {tr(rss['py_oop'], 0)} MB (saf) ve {tr(rss['py_numpy'], 0)} MB "
         f"(NumPy); nokta başına {sizeof_pt} B'a karşı {tr(tm_oop, 0)} B"],
        ["Öngörülebilir gecikme, gerçek zamanlı sistemler", "C++",
         "Çöp toplayıcı yok, nesne ömrü RAII ile belirli (tasarım özelliği; bu çalışmada ayrıca ölçülmedi)"],
        ["Hızlı prototipleme, tek seferlik analiz, sık değişen kod", "Python",
         f"Derleme adımı yok ({fs(tc2)} s'ye karşı {fs(C.cmp('python', 'yorumlayıcı başlatma'))} s başlatma); "
         f"küçük veride sonuca daha hızlı ulaşma; %{tr(100 * (cc - pc) / cc, 0)} daha az kod"],
        ["Standart sayısal işlemlerle ifade edilebilen veri analizi / makine öğrenmesi", "Python + NumPy",
         f"Saf Python'dan {tr(r_pynp[0], 1)}–{tr(r_pynp[1], 1)} kat hızlı, C++'ın {tr(r_np[0], 1)}–{tr(r_np[1], 1)} katı "
         "sürede; ancak bellek kullanımı en yüksek"],
        ["Çok sayıda küçük nesne tutmak gereken Python kodu", "Python + __slots__ veya NumPy dizisi",
         f"Nokta başına {tr(tm_oop, 0)} B → {tr(tm_sl, 0)} B (__slots__) → {tr(tm_np, 0)} B (NumPy)"],
        ["Hem performans hem kolay kullanım", "C++ çekirdek + Python arayüz",
         "NumPy'nin kendisi bu modelin örneğidir: hesaplama C'de, kullanım Python'da"],
    ], [6.0, 3.0, 7.0], caption="Gereksinime göre dil seçimi.", align=["l", "l", "l"], font_size=8.5)
    R.p("Sonuç olarak, **çalışma süresi ve bellek** birincil kısıt olduğunda, özellikle algoritma hazır bir kütüphane "
        "işlemiyle ifade edilemiyorsa C++ açık ara üstündür. **Geliştirme hızı, okunabilirlik ve deneme-yanılma** ön "
        "plandaysa Python daha uygundur. Hesap NumPy gibi bir kütüphaneye aktarılabildiğinde Python, performans farkını "
        "büyük ölçüde kapatır, ancak bunun bedeli bellek kullanımıdır. Ölçümlerimiz, \"Python yavaştır\" ifadesinin "
        "aslında \"saf Python'da yazılmış sayısal döngüler yavaştır\" anlamına geldiğini göstermektedir: aynı dilde, "
        "doğru kütüphaneyle yazılan kod bir büyüklük mertebesi hızlanmaktadır.")
    R.p("**Ek kriterler:** Geliştirme süresi bu çalışmada nicel olarak ölçülmemiştir (kodlar yapay zeka desteğiyle "
        "yazıldığından anlamlı bir süre ölçümü yapılamazdı). Nitel olarak, Python'da derleme adımının olmaması, kısa söz "
        "dizimi ve etkileşimli çalışma imkânı denemeleri hızlandırmıştır. C++'ta ise tip hatalarının derleme sırasında "
        "yakalanması (Bölüm 3.5) ve değer semantiği (Bölüm 3.4) belirli hata türlerini baştan önlemiştir.")

    R.h2("5.3 Bu Çalışmanın Bize Katkısı")
    if not final:
        R.p("[Grup tarafından gözden geçirilip düzenlenecektir.]", italic=True, space_after=4)
    R.p("Bu ödev, derslerde ayrı ayrı gördüğümüz soyut sınıf, sanal fonksiyon, kalıtım ve kapsülleme kavramlarının "
        "iki dilde aynı fikri farklı mekanizmalarla nasıl gerçekleştirdiğini somut olarak görmemizi sağladı. Özellikle "
        "C++'taki değer semantiği ile Python'daki referans semantiği arasındaki fark, merkez noktasını kopyalama "
        "örneğinde (Bölüm 3.4) bizim için çok öğretici oldu. Ölçüm tarafında bizi en çok şaşırtan, Python'da metot "
        "çağrısını tamamen kaldırmanın süreyi çok az değiştirmesi, NumPy'nin ise aynı dilde bir büyüklük mertebesi "
        "hız kazandırması oldu. \"Python yavaş\" yargısının nereden geldiğini artık daha iyi anlıyoruz. Ölçüm yaparken de "
        "dikkatli olmak gerektiğini öğrendik: ilk ölçümümüzde bellek değerlerine, ölçümü başlatan betiğin belleği de "
        "karışmıştı. Olumsuz tarafta, ölçümlerin tek bir " + ("bulut makinesinde" if on_cloud else "bilgisayarda") +
        " yapılması sonuçların genellenebilirliğini "
        "sınırlıyor. Ayrıca yapay zeka desteği işin önemli bir kısmını üstlendiği için kodu ve sonuçları gerçekten "
        "anlamak adına ayrıca zaman ayırmamız gerekti.")

    # =================================================================== 6. REFERANSLAR
    R.h1("6. REFERANSLAR")
    R.h2("6.1 Kaynaklar")
    refs = [
        "S. P. Lloyd, \"Least squares quantization in PCM,\" IEEE Transactions on Information Theory, vol. 28, no. 2, "
        "pp. 129–137, 1982. doi: 10.1109/TIT.1982.1056489",
        "J. MacQueen, \"Some methods for classification and analysis of multivariate observations,\" in Proc. 5th Berkeley "
        "Symposium on Mathematical Statistics and Probability, vol. 1, pp. 281–297, 1967.",
        "L. Prechelt, \"An empirical comparison of seven programming languages,\" IEEE Computer, vol. 33, no. 10, "
        "pp. 23–29, 2000.",
        "M. Fourment and M. R. Gillings, \"A comparison of common programming languages used in bioinformatics,\" BMC "
        "Bioinformatics, vol. 9, art. 82, 2008. doi: 10.1186/1471-2105-9-82",
        "R. Pereira, M. Couto, F. Ribeiro, R. Rua, J. Cunha, J. P. Fernandes and J. Saraiva, \"Energy efficiency across "
        "programming languages: how do energy, time, and memory relate?,\" in Proc. 10th ACM SIGPLAN International "
        "Conference on Software Language Engineering (SLE'17), 2017. doi: 10.1145/3136014.3136031",
        "I. Gouy, \"The Computer Language Benchmarks Game.\" https://benchmarksgame-team.pages.debian.net/benchmarksgame/ "
        "(erişim: 25.11.2026)",
        "C. R. Harris et al., \"Array programming with NumPy,\" Nature, vol. 585, pp. 357–362, 2020. "
        "doi: 10.1038/s41586-020-2649-2",
        "K. Driesen and U. Hölzle, \"The direct cost of virtual function calls in C++,\" in Proc. OOPSLA '96, ACM SIGPLAN "
        "Notices, vol. 31, no. 10, pp. 306–323, 1996. doi: 10.1145/236337.236369",
        "M. Shannon, \"PEP 659 – Specializing Adaptive Interpreter,\" Python Enhancement Proposals, 2021. "
        "https://peps.python.org/pep-0659/",
        "Python Software Foundation, \"The Python Language Reference – 3. Data model (__slots__).\" "
        "https://docs.python.org/3/reference/datamodel.html#slots",
        "Python Software Foundation, \"abc — Abstract Base Classes.\" https://docs.python.org/3/library/abc.html",
        "Python Software Foundation, \"tracemalloc — Trace memory allocations.\" "
        "https://docs.python.org/3/library/tracemalloc.html",
        "B. Stroustrup, The C++ Programming Language, 4th ed. Addison-Wesley, 2013.",
        "D. E. Knuth, The Art of Computer Programming, Vol. 2: Seminumerical Algorithms, 3rd ed. Addison-Wesley, 1997.",
        "cppreference.com, \"std::vector\" ve \"std::unique_ptr.\" https://en.cppreference.com/w/cpp/container/vector, "
        "https://en.cppreference.com/w/cpp/memory/unique_ptr",
        "The Linux man-pages project, \"proc(5) — /proc/pid/status (VmHWM).\" "
        "https://man7.org/linux/man-pages/man5/proc.5.html",
    ]
    for i, ref in enumerate(refs, 1):
        para = R.p(f"[{i}]  {ref}", align="left", space_after=3)
        para.paragraph_format.left_indent = __import__("docx.shared", fromlist=["Cm"]).Cm(0.9)
        para.paragraph_format.first_line_indent = __import__("docx.shared", fromlist=["Cm"]).Cm(-0.9)

    R.h2("6.2 Kullanılan Yapay Zeka Araçları")
    R.p("Bu çalışmada Anthropic firmasının geliştirdiği yapay zeka asistanı **Claude** (Claude Opus 5.5 modeli; "
        "Claude uygulaması üzerinden, kod çalıştırma ortamıyla birlikte) kullanılmıştır. Claude'dan şu konularda yardım "
        "alınmıştır:")
    R.bullets([
        "Proje fikrinin ve kapsamının belirlenmesi ile görev tanımının hazırlanması,",
        "C++ ve Python (saf, __slots__ ve NumPy) kodlarının yazılması,",
        "Veri üretimi, ölçüm, doğruluk kontrolü ve özetleme scriptlerinin hazırlanması ve ölçümlerin çalıştırılması,",
        "Grafiklerin, UML sınıf diyagramının ve akış diyagramının üretilmesi,",
        "Literatür kaynaklarının bulunup doğrulanması ve bu rapor taslağının yazılması.",
    ])
    if on_cloud:
        R.p("Ölçümler, Claude'un kod çalıştırma ortamı olan bulut tabanlı bir Linux sanal makinesinde (özellikleri "
            "Bölüm 4.1'de) Claude tarafından çalıştırılmıştır. Rapordaki tüm sayılar bu çalıştırmalarda üretilen CSV "
            "dosyalarından bir script ile otomatik olarak alınmıştır; tahmini veya temsili hiçbir değer kullanılmamıştır. "
            "Kod, sonuçlar ve rapor grup tarafından incelenmiş ve düzenlenmiştir.")
    else:
        R.p("Kod ve ölçüm scriptleri Claude ile hazırlanmıştır. Ölçümler, grup üyesinin kendi bilgisayarında "
            f"({model}) Claude'un yardımıyla, Claude masaüstü uygulaması üzerinden çalıştırılmıştır"
            + (" (bu bilgisayardaki Linux sanal makinesinde; Bölüm 4.1)" if in_vm else "") + ". "
            "Daha önce aynı deney Claude'un bulut tabanlı kod çalıştırma ortamında ön ölçüm olarak bir kez "
            "çalıştırılmıştır; rapordaki sayıların tamamı grup bilgisayarındaki ölçümlerden alınmıştır. Tüm sayılar bu "
            "çalıştırmalarda üretilen CSV dosyalarından bir script ile otomatik olarak alınmıştır; tahmini veya temsili "
            "hiçbir değer kullanılmamıştır. Kod, sonuçlar ve rapor grup tarafından incelenmiş ve düzenlenmiştir.")
    if not final:
        R.p("[Grup, yukarıdaki metni kendi kullanımına göre düzeltebilir.]", italic=True)

    R.h2("6.3 Kaynak Kodların Bağlantısı")
    R.p(f"Kaynak kodlar, ölçüm scriptleri ve ham sonuçlar: {cfg['github_baglantisi']}")
    R.p("Kodların tamamı ayrıca Ek A, Ek B ve Ek C'de verilmiştir. Tüm deney tek komutla tekrarlanabilir: "
        "`python run_all.py` (ayrıntılar README.md dosyasındadır).")

    # =================================================================== 7. EK
    R.h1("7. EK")
    R.p("Ekler: **Ek A** C++ kaynak kodları · **Ek B** Python kaynak kodları (saf, __slots__, NumPy) · **Ek C** ölçüm ve "
        "analiz scriptleri · **Ek D** özet ölçüm tablosu · **Ek E** ham ölçüm tablosu (her çalıştırma) · **Ek F** "
        "Python tracemalloc ölçümleri · **Ek G** deney ortamının ham çıktısı.")
    _appendix_code(R, "Ek A. C++ Kaynak Kodları", "cpp",
                   ["include/Point.hpp", "include/DistanceMetric.hpp", "include/Cluster.hpp", "include/Lcg.hpp",
                    "include/KMeans.hpp", "src/KMeans.cpp", "include/DataLoader.hpp", "src/DataLoader.cpp",
                    "include/ResourceUsage.hpp", "src/ResourceUsage.cpp", "include/DispatchVariants.hpp",
                    "src/main.cpp", "Makefile"])
    _appendix_code(R, "Ek B. Python Kaynak Kodları", "python",
                   ["kmeans_py/__init__.py", "kmeans_py/point.py", "kmeans_py/distance.py", "kmeans_py/cluster.py",
                    "kmeans_py/lcg.py", "kmeans_py/kmeans.py", "kmeans_py/kmeans_inlined.py", "kmeans_py/kmeans_numpy.py",
                    "kmeans_py/data_io.py", "kmeans_py/resource_usage.py", "main.py"])
    _appendix_code(R, "Ek C. Ölçüm ve Analiz Scriptleri", ".",
                   ["run_all.py", "benchmark/generate_data.py", "benchmark/measure.py", "benchmark/run_benchmarks.py",
                    "benchmark/check_correctness.py", "benchmark/sysinfo.py", "benchmark/measure_compile.py",
                    "benchmark/object_sizes.py", "benchmark/count_loc.py", "benchmark/summarize.py",
                    "benchmark/make_figures.py"], new_page=True)

    R.h2("Ek D. Özet Ölçüm Tablosu")
    names_all = {"cpp_O2": "C++ -O2", "cpp_O0": "C++ -O0", "py_oop": "Py saf", "py_slots": "Py slots",
                 "py_numpy": "NumPy", "cpp_O2_template": "C++ -O2 şablon", "cpp_O2_direct": "C++ -O2 doğrudan",
                 "cpp_O0_template": "C++ -O0 şablon", "cpp_O0_direct": "C++ -O0 doğrudan", "py_inline": "Py formül döngüde"}
    exp_tr = {"main": "ana", "dispatch": "çağrı", "manhattan": "manh."}
    rows = []
    for _, r in C.s.iterrows():
        rows.append([exp_tr[r.experiment], names_all[r.config], "Ö" if r.metric == "euclidean" else "M", tri(r.n),
                     fs(r.fit_s_mean), fs(r.fit_s_std), fs(r.fit_s_min), fs(r.read_s_mean), fs(r.wall_s_mean),
                     tr(r.peak_rss_mb_mean, 1), tr(r.cpu_pct_mean, 1)])
    R.table(["Deney", "Yapılandırma", "Met.", "N", "fit ort.", "fit std", "fit min", "okuma", "duvar", "RSS MB", "CPU %"],
            rows, [1.15, 2.6, 0.9, 1.45, 1.35, 1.35, 1.35, 1.3, 1.35, 1.25, 1.15],
            caption=f"Tüm yapılandırmalar için özet ({C.reps} tekrar; süreler saniye). Met.: Ö = Öklid, M = Manhattan.",
            align=["l", "l", "c", "r", "r", "r", "r", "r", "r", "r", "r"], font_size=7)

    R.h2("Ek E. Ham Ölçüm Tablosu")
    rows = []
    for _, r in C.raw.iterrows():
        rows.append([exp_tr[r.experiment], names_all[r.config], "Ö" if r.metric == "euclidean" else "M", tri(r.n),
                     str(r.rep), fs(r.fit_s), fs(r.read_s), fs(r.wall_s), fs(r.user_s), fs(r.sys_s), tr(r.peak_rss_mb, 1)])
    R.table(["Deney", "Yapılandırma", "Met.", "N", "Tekrar", "fit [s]", "okuma [s]", "duvar [s]", "user [s]", "sys [s]",
             "RSS MB"], rows, [1.15, 2.6, 0.9, 1.45, 1.1, 1.4, 1.4, 1.4, 1.4, 1.3, 1.2],
            caption=f"Her çalıştırmanın ham değerleri ({len(C.raw)} çalıştırma; results/raw_results.csv).",
            align=["l", "l", "c", "r", "c", "r", "r", "r", "r", "r", "r"], font_size=6.5)

    R.h2("Ek F. Python tracemalloc Ölçümleri")
    rows = [[{"oop": "Saf (Point)", "slots": "__slots__", "numpy": "NumPy"}[r.variant], tri(r.n),
             tr(r.bytes_per_point_mean, 2), tr(r.traced_mb_mean, 3), tr(r.traced_peak_mb_mean, 3)] for _, r in C.tm.iterrows()]
    R.table(["Varyant", "N", "B/nokta", "Yüklemeden sonra [MB]", "Yükleme sırasında tepe [MB]"], rows,
            [3.2, 2.4, 2.8, 3.8, 3.8], caption=f"Veri yüklemesinin tracemalloc ile ölçülen belleği ({C.reps} tekrar "
            "ortalaması). NumPy'de küçük N'de sabit ek yük nokta başına değeri büyütmektedir.", font_size=8.5)

    R.h2("Ek G. Deney Ortamının Ham Çıktısı (lscpu)")
    raw_l = sy.get("raw_lscpu", "")
    raw_l = "\n".join(l for l in raw_l.splitlines() if not l.strip().startswith("Flags"))
    R.code_block(raw_l or "(lscpu çıktısı yok)", size=7)

    # =================================================================== 8. KATKILAR
    R.h1("8. GRUP ÜYELERİNİN KATKILARI")
    if not final:
        R.p("[Bu bölüm grup tarafından doldurulacaktır.]", italic=True)
    R.table(["Ad Soyad", "Öğrenci No", "Katkı"], [[m["ad_soyad"], m["ogrenci_no"], m["katki"]] for m in cfg["grup_uyeleri"]],
            [4.5, 3.0, 8.5], caption="Grup üyelerinin katkıları.", align=["l", "c", "l"], font_size=9.5)
    if show_dist:
        _suggested_roles(R)
    if not final:
        R.p("Not: Bu bölüm doldurulacaktır.", italic=True)
    return R


def _suggested_roles(R):
    R.p("Önerilen görev dağılımı (grup kendi yaptığı işe göre değiştirmelidir):", space_after=2)
    R.table(["Rol", "Sorumluluklar"], [
        ["1. üye: C++ gerçekleştirimi", "C++ sınıfları, Makefile, -O0/-O2 ve sanal çağrı (şablon/doğrudan) varyantları, "
                                        "Bölüm 3'teki C++ kod parçalarının açıklaması"],
        ["2. üye: Python gerçekleştirimi", "Saf Python sınıfları, __slots__ ve NumPy sürümleri, Bölüm 3'teki Python kod "
                                           "parçalarının açıklaması"],
        ["3. üye: Ölçüm ve grafikler", "Veri üretimi, ölçüm scriptleri, doğruluk kontrolü, tablolar ve grafikler, "
                                       "Bölüm 4"],
        ["4. üye: Rapor ve literatür", "Literatür taraması, Bölüm 1, 2 ve 5, raporun bütünlüğü, referanslar, README ve "
                                       "GitHub"],
    ], [5.0, 11.0], caption="Önerilen dört kişilik görev dağılımı.", align=["l", "l"], font_size=9)


def _appendix_code(R, title, base, files, new_page=False):
    R.h2(title, page_break=new_page)
    for f in files:
        path = os.path.join(ROOT, base, f)
        txt = open(path, encoding="utf-8").read().replace("\t", "    ")
        R.code_block(txt, title=os.path.normpath(os.path.join(base, f)).replace("\\", "/"), size=6.8)


# ============================================================================ içindekiler sayfaları
def find_pages(docx_path, headings):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice or not shutil.which("pdftotext"):
        return None
    tmp = tempfile.mkdtemp()
    subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp, docx_path],
                   capture_output=True, timeout=600)
    pdf = os.path.join(tmp, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
    if not os.path.exists(pdf):
        return None
    txt = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True).stdout
    pages = txt.split("\f")
    norm = lambda s: re.sub(r"\s+", " ", s).strip()  # noqa: E731
    result, cur = [], 1
    first_body = None
    for i, pg in enumerate(pages):
        if any(norm(l) == norm(headings[0][1]) for l in pg.splitlines()):
            first_body = i
            break
    cur = first_body if first_body is not None else 1
    def has(page, h):
        lines = [norm(l) for l in page.splitlines() if norm(l)]
        cands = set(lines) | {a + " " + b for a, b in zip(lines, lines[1:])}  # iki satıra taşan başlıklar
        return norm(h) in cands

    for lvl, h in headings:
        found = None
        for i in range(cur, len(pages)):
            if has(pages[i], h):
                found = i
                break
        if found is None:
            result.append((lvl, h, ""))
            continue
        cur = found
        result.append((lvl, h, str(found + 1)))
    shutil.rmtree(tmp, ignore_errors=True)
    return result, len(pages)


def main():
    C = Ctx()
    R0 = build(C)                         # 1) başlık listesini çıkar
    heads = R0.headings
    R1 = build(C, [(l, h, "00") for l, h in heads])   # 2) yer tutuculu içindekiler
    R1.save(OUT)
    fp = find_pages(OUT, heads)
    if fp:
        entries, npages = fp
        R2 = build(C, entries)            # 3) gerçek sayfa numaralarıyla
        R2.save(OUT)
        print(f"Rapor yazıldı: {OUT} ({npages} sayfa)")
    else:
        print(f"Rapor yazıldı: {OUT} (içindekiler sayfa numaraları için Word'de alanı güncelleyin)")


if __name__ == "__main__":
    main()

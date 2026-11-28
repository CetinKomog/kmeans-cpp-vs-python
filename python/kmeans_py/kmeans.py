"""kmeans.py — Lloyd K-Means algoritması (nesne yönelimli, saf Python)."""
from .cluster import Cluster
from .distance import DistanceMetric
from .lcg import choose_initial_indices


class KMeans:
    """K-Means modeli. Mesafe metriği bir DistanceMetric nesnesi olarak verilir
    (çok biçimlilik: hangi distance() metodunun çalışacağı nesnenin sınıfına bağlıdır)."""

    def __init__(self, k: int, iterations: int, metric: DistanceMetric, seed: int = 42):
        if k <= 0:
            raise ValueError("k > 0 olmalı")
        if not isinstance(metric, DistanceMetric):
            raise TypeError("metric bir DistanceMetric olmalı")
        self.k = k
        self.iterations = iterations
        self.metric = metric
        self.seed = seed
        self.clusters = []
        self.inertia_ = 0.0

    def fit(self, points: list) -> "KMeans":
        """Sabit sayıda (iterations) atama + güncelleme adımı, erken durma yok.
        Liste kopyalanmaz; her noktanın cluster özniteliği güncellenir."""
        self._init_centroids(points)
        for _ in range(self.iterations):
            self._assign_step(points)
            self._update_step()
        self.inertia_ = self._compute_inertia(points)
        return self

    def _init_centroids(self, points: list) -> None:
        if len(points) < self.k:
            raise ValueError("nokta sayısı k'dan küçük")
        self.clusters = [Cluster(points[i]) for i in choose_initial_indices(len(points), self.k, self.seed)]

    def _assign_step(self, points: list) -> None:
        """Atama adımı: her nokta en yakın merkeze atanır. O(N * K) mesafe hesabı."""
        clusters = self.clusters  # yerel değişkene almak, her erişimde öznitelik aramasını önler
        metric = self.metric
        k = self.k
        for c in clusters:
            c.reset()
        for p in points:
            best = 0
            best_dist = metric.distance(p, clusters[0].centroid)  # dinamik metot çözümleme
            for j in range(1, k):
                d = metric.distance(p, clusters[j].centroid)
                if d < best_dist:  # eşitlikte küçük indeks kazanır
                    best_dist = d
                    best = j
            p.cluster = best
            clusters[best].add(p)

    def _update_step(self) -> None:
        """Güncelleme adımı: her küme merkezi üyelerinin ortalaması olur. O(K)."""
        for c in self.clusters:
            c.update_centroid()

    def _compute_inertia(self, points: list) -> float:
        """Toplam hata: her noktanın kendi merkezine mesafesinin karelerinin toplamı."""
        total = 0.0
        metric = self.metric
        clusters = self.clusters
        for p in points:
            d = metric.distance(p, clusters[p.cluster].centroid)
            total += d * d
        return total

    def centroids(self) -> list:
        return [(c.centroid.x, c.centroid.y) for c in self.clusters]

    def cluster_sizes(self) -> list:
        return [c.size for c in self.clusters]


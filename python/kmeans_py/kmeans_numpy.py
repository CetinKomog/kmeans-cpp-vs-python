"""kmeans_numpy.py — aynı algoritmanın NumPy ile vektörleştirilmiş sürümü.

Sınıf yapısı korunmuştur (soyut metrik + iki türev + KMeans sınıfı), ancak noktalar tek tek
nesne olarak değil, (N, 2) boyutlu bitişik bir float64 dizisinde tutulur. Döngüler Python
yorumlayıcısında değil, NumPy'nin C ile yazılmış iç döngülerinde çalışır.

Sonuçların saf sürümle aynı olması için:
- mesafeler aynı formülle ve aynı işlem sırasıyla hesaplanır (nokta - merkez),
- np.argmin eşitlikte ilk (küçük) indeksi seçer,
- np.bincount ağırlıkları dizideki sırayla topladığı için küme toplamları aynı sırayla oluşur.
"""
from abc import ABC, abstractmethod

import numpy as np

from .lcg import choose_initial_indices


class VectorDistanceMetric(ABC):
    """Soyut taban: tüm noktalar ile tüm merkezler arasındaki mesafe matrisini döndürür."""

    @abstractmethod
    def pairwise(self, X: np.ndarray, C: np.ndarray) -> np.ndarray:
        """X: (N, 2), C: (K, 2) → (N, K) mesafe matrisi."""

    @abstractmethod
    def rowwise(self, X: np.ndarray, C: np.ndarray) -> np.ndarray:
        """X: (N, 2), C: (N, 2) → (N,) satır satır mesafe."""


class EuclideanDistanceNP(VectorDistanceMetric):
    def pairwise(self, X, C):
        dx = X[:, 0:1] - C[:, 0]  # yayınlama (broadcasting): (N,1) - (K,) → (N,K)
        dy = X[:, 1:2] - C[:, 1]
        return np.sqrt(dx * dx + dy * dy)

    def rowwise(self, X, C):
        dx = X[:, 0] - C[:, 0]
        dy = X[:, 1] - C[:, 1]
        return np.sqrt(dx * dx + dy * dy)


class ManhattanDistanceNP(VectorDistanceMetric):
    def pairwise(self, X, C):
        return np.abs(X[:, 0:1] - C[:, 0]) + np.abs(X[:, 1:2] - C[:, 1])

    def rowwise(self, X, C):
        return np.abs(X[:, 0] - C[:, 0]) + np.abs(X[:, 1] - C[:, 1])


def make_metric_np(name: str) -> VectorDistanceMetric:
    if name == "euclidean":
        return EuclideanDistanceNP()
    if name == "manhattan":
        return ManhattanDistanceNP()
    raise ValueError(f"bilinmeyen metrik: {name}")


class KMeansNumPy:
    def __init__(self, k: int, iterations: int, metric: VectorDistanceMetric, seed: int = 42):
        self.k = k
        self.iterations = iterations
        self.metric = metric
        self.seed = seed
        self.centroids_ = None
        self.labels_ = None
        self.counts_ = None
        self.inertia_ = 0.0

    def fit(self, X: np.ndarray) -> "KMeansNumPy":
        n = X.shape[0]
        idx = choose_initial_indices(n, self.k, self.seed)
        C = X[idx].copy()  # merkezler verinin kopyası
        xs = np.ascontiguousarray(X[:, 0])
        ys = np.ascontiguousarray(X[:, 1])
        labels = None
        counts = None
        for _ in range(self.iterations):
            D = self.metric.pairwise(X, C)         # (N, K) — atama adımı
            labels = np.argmin(D, axis=1)
            counts = np.bincount(labels, minlength=self.k)
            sx = np.bincount(labels, weights=xs, minlength=self.k)  # güncelleme adımı
            sy = np.bincount(labels, weights=ys, minlength=self.k)
            nonempty = counts > 0                  # boş küme: merkez değişmez
            C[nonempty, 0] = sx[nonempty] / counts[nonempty]
            C[nonempty, 1] = sy[nonempty] / counts[nonempty]
        d = self.metric.rowwise(X, C[labels])
        self.inertia_ = float(np.sum(d * d))
        self.centroids_ = C
        self.labels_ = labels
        self.counts_ = counts
        return self

    def centroids(self) -> list:
        return [(float(x), float(y)) for x, y in self.centroids_]

    def cluster_sizes(self) -> list:
        return [int(c) for c in self.counts_]

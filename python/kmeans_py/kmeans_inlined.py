"""kmeans_inlined.py — "metot çağrısı maliyeti" ek deneyi için KMeans varyantı."""
from math import sqrt

from .kmeans import KMeans


class KMeansInlined(KMeans):
    """"Sanal fonksiyon maliyeti" ek deneyi için: Öklid formülü döngüye gömülü,
    metot çağrısı yok. Algoritma ve toplama sırası KMeans ile birebir aynıdır."""

    def _assign_step(self, points: list) -> None:
        clusters = self.clusters
        k = self.k
        for c in clusters:
            c.reset()
        for p in points:
            best = 0
            c0 = clusters[0].centroid
            dx = p.x - c0.x
            dy = p.y - c0.y
            best_dist = sqrt(dx * dx + dy * dy)
            for j in range(1, k):
                cj = clusters[j].centroid
                dx = p.x - cj.x
                dy = p.y - cj.y
                d = sqrt(dx * dx + dy * dy)
                if d < best_dist:
                    best_dist = d
                    best = j
            p.cluster = best
            clusters[best].add(p)

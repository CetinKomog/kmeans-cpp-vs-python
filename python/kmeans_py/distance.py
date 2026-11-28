"""distance.py — soyut mesafe sınıfı ve iki somut türev."""
from abc import ABC, abstractmethod
from math import fabs, sqrt


class DistanceMetric(ABC):
    """Soyut taban sınıf. distance() soyut metot olduğu için bu sınıftan nesne üretilemez
    (TypeError). Türetilmiş sınıflar distance() metodunu tanımlamak zorundadır."""

    @abstractmethod
    def distance(self, a, b) -> float:
        """İki nokta arasındaki mesafe. Hangi metodun çalışacağı, çağrı anında
        nesnenin sınıfına bakılarak (dinamik olarak) belirlenir."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Metriğin adı."""


class EuclideanDistance(DistanceMetric):
    """Öklid mesafesi: sqrt(dx^2 + dy^2)"""

    def distance(self, a, b) -> float:
        dx = a.x - b.x
        dy = a.y - b.y
        return sqrt(dx * dx + dy * dy)

    @property
    def name(self) -> str:
        return "euclidean"


class ManhattanDistance(DistanceMetric):
    """Manhattan mesafesi: |dx| + |dy|"""

    def distance(self, a, b) -> float:
        return fabs(a.x - b.x) + fabs(a.y - b.y)

    @property
    def name(self) -> str:
        return "manhattan"


def make_metric(name: str) -> DistanceMetric:
    """Fabrika fonksiyonu: isimden metrik nesnesi üretir."""
    if name == "euclidean":
        return EuclideanDistance()
    if name == "manhattan":
        return ManhattanDistance()
    raise ValueError(f"bilinmeyen metrik: {name}")

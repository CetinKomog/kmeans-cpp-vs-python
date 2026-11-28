"""point.py — 2 boyutlu nokta sınıfları."""


class Point:
    """Bir veri noktası: (x, y) koordinatları ve atandığı kümenin indeksi.

    Python'da her nesne heap'te ayrı ayrı tutulur; listede yalnızca nesnelere
    işaretçiler (referanslar) bulunur. x ve y de ayrı float nesneleridir.
    Öznitelikler nesneye ait bir sözlükte (__dict__) tutulabilir.
    """

    def __init__(self, x: float, y: float, cluster: int = -1):
        self.x = x
        self.y = y
        self.cluster = cluster  # -1: henüz bir kümeye atanmadı

    def __repr__(self) -> str:
        return f"Point({self.x}, {self.y}, cluster={self.cluster})"


class PointSlots:
    """__slots__ kullanan nokta: öznitelikler sabit yuvalarda tutulur, __dict__ oluşturulmaz.

    Bellek deneyinde Point ile karşılaştırılır. Arayüzü Point ile aynıdır
    (duck typing: aynı özniteliklere sahip her nesne aynı kodla kullanılabilir).
    """

    __slots__ = ("x", "y", "cluster")

    def __init__(self, x: float, y: float, cluster: int = -1):
        self.x = x
        self.y = y
        self.cluster = cluster

    def __repr__(self) -> str:
        return f"PointSlots({self.x}, {self.y}, cluster={self.cluster})"

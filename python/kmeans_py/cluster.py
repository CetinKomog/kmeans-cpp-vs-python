"""cluster.py — bir kümenin merkezi ve güncelleme için gereken toplamlar."""


class Cluster:
    """Küme, üyelerini tek tek saklamak yerine koordinat toplamlarını ve üye sayısını tutar.

    Python'da "private" anahtar kelimesi yoktur; başında alt çizgi (_) olan adlar
    geleneksel olarak "dışarıdan dokunma" anlamına gelir.
    """

    def __init__(self, centroid):
        # Merkez, verilen noktanın KOPYASIDIR. Python'da atama referans kopyalar;
        # kopya almazsak merkezi güncellerken veri noktasını da değiştirmiş oluruz.
        self._centroid = type(centroid)(centroid.x, centroid.y)
        self._sum_x = 0.0
        self._sum_y = 0.0
        self._count = 0

    def reset(self) -> None:
        """Yeni iterasyon başında toplamları sıfırla."""
        self._sum_x = 0.0
        self._sum_y = 0.0
        self._count = 0

    def add(self, p) -> None:
        """Noktayı kümeye ekle (yalnızca toplamlar güncellenir)."""
        self._sum_x += p.x
        self._sum_y += p.y
        self._count += 1

    def update_centroid(self) -> None:
        """Merkez = üyelerin ortalaması. Küme boşsa merkez olduğu gibi bırakılır."""
        if self._count > 0:
            self._centroid.x = self._sum_x / self._count
            self._centroid.y = self._sum_y / self._count

    @property
    def centroid(self):
        return self._centroid

    @property
    def size(self) -> int:
        return self._count

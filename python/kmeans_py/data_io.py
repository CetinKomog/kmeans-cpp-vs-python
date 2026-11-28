"""data_io.py — CSV dosyasından nokta okuma."""
from .point import Point


def load_points(path: str, point_cls=Point) -> list:
    """'x,y' başlıklı CSV'yi okur, her satır için bir nokta nesnesi üretir."""
    points = []
    append = points.append
    with open(path, "r", encoding="ascii") as f:  # 'with': dosya otomatik kapanır (bağlam yöneticisi)
        next(f)  # başlık satırı
        for line in f:
            if not line.strip():
                continue
            xs, ys = line.split(",")
            append(point_cls(float(xs), float(ys)))
    return points


def load_array(path: str):
    """NumPy sürümü için: CSV'yi (N, 2) float64 dizisi olarak okur."""
    import numpy as np

    return np.loadtxt(path, delimiter=",", skiprows=1, dtype=np.float64)

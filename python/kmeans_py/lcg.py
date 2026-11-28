"""lcg.py — C++ tarafındaki Lcg sınıfının birebir aynısı (iki dilde aynı başlangıç merkezleri)."""

_MASK64 = (1 << 64) - 1  # Python tamsayıları sınırsızdır; mod 2^64'ü elle uyguluyoruz


class Lcg:
    """64 bitlik doğrusal eşlik üreteci. Sabitler C++ ile aynıdır."""

    def __init__(self, seed: int):
        self._state = seed & _MASK64

    def next(self) -> int:
        self._state = (self._state * 6364136223846793005 + 1442695040888963407) & _MASK64
        return self._state >> 33


def choose_initial_indices(n: int, k: int, seed: int) -> list:
    """[0, n) aralığından k adet FARKLI indeks seçer (seçim sırası korunur)."""
    rng = Lcg(seed)
    chosen = []
    while len(chosen) < k:
        idx = rng.next() % n
        if idx not in chosen:
            chosen.append(idx)
    return chosen

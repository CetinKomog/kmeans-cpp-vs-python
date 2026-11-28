#!/usr/bin/env python3
"""object_sizes.py — Python nesnelerinin bellek boyutlarını ölçer (bellek dökümü için).

sys.getsizeof yalnızca nesnenin kendisini verir (işaret ettiği float nesnelerini içermez);
tracemalloc ise gerçekten ayrılan tüm bellek bloklarını sayar.
Çıktı: results/object_sizes.json
"""
import json
import os
import sys
import tracemalloc

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "python"))
from kmeans_py.point import Point, PointSlots  # noqa: E402

N = 100_000


def traced_per_item(factory):
    tracemalloc.start()
    items = [factory(i) for i in range(N)]
    cur, _ = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    del items
    return cur / N


def main():
    out = {
        "python_version": sys.version.split()[0],
        "getsizeof_point": sys.getsizeof(Point(1.5, 2.5)),
        "getsizeof_point_slots": sys.getsizeof(PointSlots(1.5, 2.5)),
        "getsizeof_float": sys.getsizeof(1.5),
        "getsizeof_list_pointer": 8,
        "traced_per_point": traced_per_item(lambda i: Point(i + 0.5, i + 0.25)),
        "traced_per_point_slots": traced_per_item(lambda i: PointSlots(i + 0.5, i + 0.25)),
        "traced_per_float_in_list": traced_per_item(lambda i: i + 0.5),
        "small_int_cached": (lambda a, b: a is b)(int("7"), 7),  # küçük tamsayılar (-5..256) paylaşılır
    }
    path = os.path.join(ROOT, "results", "object_sizes.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    for k, v in out.items():
        print(f"{k:>26}: {v}")


if __name__ == "__main__":
    main()

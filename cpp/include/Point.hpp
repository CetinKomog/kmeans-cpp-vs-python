// Point.hpp — 2 boyutlu nokta sınıfı
#pragma once

// Bir veri noktası: (x, y) koordinatları ve atandığı kümenin indeksi.
// Değer semantiği (value semantics): kopyalandığında bağımsız bir nesne oluşur.
// std::vector<Point> içinde nesneler bellekte BİTİŞİK (contiguous) olarak tutulur;
// her nesne 8 + 8 + 4 (+4 hizalama dolgusu) = 24 bayttır.
struct Point {
    double x = 0.0;
    double y = 0.0;
    int cluster = -1;  // -1: henüz bir kümeye atanmadı

    Point() = default;
    Point(double x_, double y_, int cluster_ = -1) noexcept
        : x(x_), y(y_), cluster(cluster_) {}
};

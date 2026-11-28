// DistanceMetric.hpp — soyut mesafe sınıfı ve iki somut türev
#pragma once

#include <cmath>
#include <string>

#include "Point.hpp"

// Soyut taban sınıf (abstract base class / arayüz).
// distance() SAF SANAL (pure virtual, "= 0") olduğu için bu sınıftan nesne üretilemez.
// Türetilmiş sınıflar distance() fonksiyonunu override etmek zorundadır.
class DistanceMetric {
public:
    virtual ~DistanceMetric() = default;  // sanal yıkıcı: taban işaretçi ile silmede doğru yıkıcı çağrılır

    // İki nokta arasındaki mesafe. Çağrı, nesnenin dinamik tipine göre
    // çalışma zamanında vtable üzerinden çözülür (dinamik çok biçimlilik).
    virtual double distance(const Point& a, const Point& b) const = 0;

    virtual std::string name() const = 0;
};

// Öklid mesafesi: sqrt(dx^2 + dy^2)
// "final": bu sınıftan daha fazla türetme yapılamaz; derleyici, nesnenin tipini
// bildiği durumlarda sanal çağrıyı doğrudan çağrıya çevirebilir (devirtualization).
class EuclideanDistance final : public DistanceMetric {
public:
    double distance(const Point& a, const Point& b) const override {
        const double dx = a.x - b.x;
        const double dy = a.y - b.y;
        return std::sqrt(dx * dx + dy * dy);
    }
    std::string name() const override { return "euclidean"; }
};

// Manhattan mesafesi: |dx| + |dy|
class ManhattanDistance final : public DistanceMetric {
public:
    double distance(const Point& a, const Point& b) const override {
        return std::fabs(a.x - b.x) + std::fabs(a.y - b.y);
    }
    std::string name() const override { return "manhattan"; }
};

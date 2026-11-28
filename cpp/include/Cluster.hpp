// Cluster.hpp — bir kümenin merkezi ve güncelleme için gereken toplamlar
#pragma once

#include <cstddef>

#include "Point.hpp"

// Küme, üyelerini tek tek saklamak yerine koordinat toplamlarını ve üye sayısını tutar.
// Böylece merkez güncellemesi O(1) ek bellekle yapılır (noktalar kopyalanmaz).
class Cluster {
public:
    explicit Cluster(const Point& centroid) noexcept : centroid_(centroid.x, centroid.y) {}

    // Yeni iterasyon başında toplamları sıfırla
    void reset() noexcept {
        sumX_ = 0.0;
        sumY_ = 0.0;
        count_ = 0;
    }

    // Noktayı kümeye ekle (yalnızca toplamlar güncellenir)
    void add(const Point& p) noexcept {
        sumX_ += p.x;
        sumY_ += p.y;
        ++count_;
    }

    // Merkez = üyelerin ortalaması. Küme boşsa merkez olduğu gibi bırakılır.
    void updateCentroid() noexcept {
        if (count_ > 0) {
            centroid_.x = sumX_ / static_cast<double>(count_);
            centroid_.y = sumY_ / static_cast<double>(count_);
        }
    }

    const Point& centroid() const noexcept { return centroid_; }
    std::size_t size() const noexcept { return count_; }

private:  // kapsülleme: durum yalnızca metotlarla değiştirilebilir
    Point centroid_;
    double sumX_ = 0.0;
    double sumY_ = 0.0;
    std::size_t count_ = 0;
};

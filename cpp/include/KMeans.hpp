// KMeans.hpp — Lloyd K-Means algoritması (dinamik çok biçimlilik ile)
#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <vector>

#include "Cluster.hpp"
#include "DistanceMetric.hpp"
#include "Point.hpp"

class KMeans {
public:
    // Mesafe metriği std::unique_ptr ile SAHİPLENİLİR (RAII): KMeans nesnesi yok olduğunda
    // metrik nesnesi de otomatik olarak silinir; elle delete gerekmez.
    KMeans(std::size_t k, std::size_t iterations, std::unique_ptr<DistanceMetric> metric,
           std::uint64_t seed = 42);

    // Kümeleme: sabit sayıda (iterations) atama + güncelleme adımı, erken durma yok.
    // points referansla alınır (kopyalanmaz); her noktanın cluster alanı güncellenir.
    void fit(std::vector<Point>& points);

    std::vector<Point> centroids() const;
    std::vector<std::size_t> clusterSizes() const;
    double inertia() const noexcept { return inertia_; }
    const DistanceMetric& metric() const noexcept { return *metric_; }

private:
    void initCentroids(const std::vector<Point>& points);
    void assignStep(std::vector<Point>& points);
    void updateStep();
    double computeInertia(const std::vector<Point>& points) const;

    std::size_t k_;
    std::size_t iterations_;
    std::unique_ptr<DistanceMetric> metric_;  // taban sınıf işaretçisi → çok biçimlilik
    std::uint64_t seed_;
    std::vector<Cluster> clusters_;
    double inertia_ = 0.0;
};

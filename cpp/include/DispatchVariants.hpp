// DispatchVariants.hpp — "sanal fonksiyon maliyeti" ek deneyi için KMeans varyantları
//
// Ana uygulama (KMeans.hpp) mesafeyi taban sınıf işaretçisi üzerinden SANAL çağrı ile hesaplar.
// Burada aynı algoritmanın iki varyantı vardır:
//   1) KMeansStatic<Metric>: metrik tipi derleme zamanında şablon (template) parametresi olarak
//      verilir ve nesne değer olarak tutulur → statik bağlama, sanal tablo (vtable) yok.
//   2) KMeansDirect: Öklid formülü döngünün içine doğrudan yazılmıştır → hiç fonksiyon çağrısı yok.
// Algoritma, başlangıç merkezleri ve toplama sırası ana uygulama ile birebir aynıdır; bu nedenle
// sonuçlar bit düzeyinde aynı olmalıdır (main.cpp bunu çıktıda gösterir).
#pragma once

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

#include "Cluster.hpp"
#include "Lcg.hpp"
#include "Point.hpp"

template <typename Metric>
class KMeansStatic {
public:
    KMeansStatic(std::size_t k, std::size_t iterations, std::uint64_t seed = 42)
        : k_(k), iterations_(iterations), seed_(seed) {}

    void fit(std::vector<Point>& points) {
        clusters_.clear();
        clusters_.reserve(k_);
        for (std::size_t idx : chooseInitialIndices(points.size(), k_, seed_)) clusters_.emplace_back(points[idx]);

        for (std::size_t it = 0; it < iterations_; ++it) {
            for (Cluster& c : clusters_) c.reset();
            for (Point& p : points) {
                std::size_t best = 0;
                double bestDist = metric_.distance(p, clusters_[0].centroid());  // statik (sanal olmayan) çağrı
                for (std::size_t j = 1; j < k_; ++j) {
                    const double d = metric_.distance(p, clusters_[j].centroid());
                    if (d < bestDist) { bestDist = d; best = j; }
                }
                p.cluster = static_cast<int>(best);
                clusters_[best].add(p);
            }
            for (Cluster& c : clusters_) c.updateCentroid();
        }
        inertia_ = 0.0;
        for (const Point& p : points) {
            const double d = metric_.distance(p, clusters_[static_cast<std::size_t>(p.cluster)].centroid());
            inertia_ += d * d;
        }
    }

    std::vector<Point> centroids() const {
        std::vector<Point> out;
        for (const Cluster& c : clusters_) out.push_back(c.centroid());
        return out;
    }
    std::vector<std::size_t> clusterSizes() const {
        std::vector<std::size_t> out;
        for (const Cluster& c : clusters_) out.push_back(c.size());
        return out;
    }
    double inertia() const noexcept { return inertia_; }

private:
    std::size_t k_, iterations_;
    std::uint64_t seed_;
    Metric metric_;  // değer olarak tutulur: tipi derleme zamanında bilinir
    std::vector<Cluster> clusters_;
    double inertia_ = 0.0;
};

// Öklid formülü döngüye gömülü, fonksiyon çağrısı yok
class KMeansDirect {
public:
    KMeansDirect(std::size_t k, std::size_t iterations, std::uint64_t seed = 42)
        : k_(k), iterations_(iterations), seed_(seed) {}

    void fit(std::vector<Point>& points) {
        clusters_.clear();
        clusters_.reserve(k_);
        for (std::size_t idx : chooseInitialIndices(points.size(), k_, seed_)) clusters_.emplace_back(points[idx]);

        for (std::size_t it = 0; it < iterations_; ++it) {
            for (Cluster& c : clusters_) c.reset();
            for (Point& p : points) {
                std::size_t best = 0;
                double dx = p.x - clusters_[0].centroid().x;
                double dy = p.y - clusters_[0].centroid().y;
                double bestDist = std::sqrt(dx * dx + dy * dy);
                for (std::size_t j = 1; j < k_; ++j) {
                    dx = p.x - clusters_[j].centroid().x;
                    dy = p.y - clusters_[j].centroid().y;
                    const double d = std::sqrt(dx * dx + dy * dy);
                    if (d < bestDist) { bestDist = d; best = j; }
                }
                p.cluster = static_cast<int>(best);
                clusters_[best].add(p);
            }
            for (Cluster& c : clusters_) c.updateCentroid();
        }
        inertia_ = 0.0;
        for (const Point& p : points) {
            const Point& c = clusters_[static_cast<std::size_t>(p.cluster)].centroid();
            const double dx = p.x - c.x, dy = p.y - c.y;
            const double d = std::sqrt(dx * dx + dy * dy);
            inertia_ += d * d;
        }
    }

    std::vector<Point> centroids() const {
        std::vector<Point> out;
        for (const Cluster& c : clusters_) out.push_back(c.centroid());
        return out;
    }
    std::vector<std::size_t> clusterSizes() const {
        std::vector<std::size_t> out;
        for (const Cluster& c : clusters_) out.push_back(c.size());
        return out;
    }
    double inertia() const noexcept { return inertia_; }

private:
    std::size_t k_, iterations_;
    std::uint64_t seed_;
    std::vector<Cluster> clusters_;
    double inertia_ = 0.0;
};

// KMeans.cpp — KMeans sınıfının uygulaması
#include "KMeans.hpp"

#include <stdexcept>
#include <utility>

#include "Lcg.hpp"

KMeans::KMeans(std::size_t k, std::size_t iterations, std::unique_ptr<DistanceMetric> metric,
               std::uint64_t seed)
    : k_(k), iterations_(iterations), metric_(std::move(metric)), seed_(seed) {
    if (k_ == 0) throw std::invalid_argument("k > 0 olmalı");
    if (!metric_) throw std::invalid_argument("mesafe metriği boş olamaz");
}

void KMeans::initCentroids(const std::vector<Point>& points) {
    if (points.size() < k_) throw std::invalid_argument("nokta sayısı k'dan küçük");
    clusters_.clear();
    clusters_.reserve(k_);
    for (std::size_t idx : chooseInitialIndices(points.size(), k_, seed_)) {
        clusters_.emplace_back(points[idx]);  // merkez, noktanın KOPYASIDIR
    }
}

// Atama adımı: her nokta en yakın merkeze atanır. O(N * K) mesafe hesabı.
void KMeans::assignStep(std::vector<Point>& points) {
    for (Cluster& c : clusters_) c.reset();

    for (Point& p : points) {
        std::size_t best = 0;
        double bestDist = metric_->distance(p, clusters_[0].centroid());  // sanal çağrı
        for (std::size_t j = 1; j < k_; ++j) {
            const double d = metric_->distance(p, clusters_[j].centroid());  // sanal çağrı
            if (d < bestDist) {  // eşitlikte küçük indeks kazanır
                bestDist = d;
                best = j;
            }
        }
        p.cluster = static_cast<int>(best);
        clusters_[best].add(p);
    }
}

// Güncelleme adımı: her küme merkezi üyelerinin ortalaması olur. O(K).
void KMeans::updateStep() {
    for (Cluster& c : clusters_) c.updateCentroid();
}

// Toplam hata (inertia): her noktanın kendi merkezine mesafesinin karelerinin toplamı.
double KMeans::computeInertia(const std::vector<Point>& points) const {
    double total = 0.0;
    for (const Point& p : points) {
        const double d = metric_->distance(p, clusters_[static_cast<std::size_t>(p.cluster)].centroid());
        total += d * d;
    }
    return total;
}

void KMeans::fit(std::vector<Point>& points) {
    initCentroids(points);
    for (std::size_t it = 0; it < iterations_; ++it) {
        assignStep(points);
        updateStep();
    }
    inertia_ = computeInertia(points);
}

std::vector<Point> KMeans::centroids() const {
    std::vector<Point> out;
    out.reserve(clusters_.size());
    for (const Cluster& c : clusters_) out.push_back(c.centroid());
    return out;
}

std::vector<std::size_t> KMeans::clusterSizes() const {
    std::vector<std::size_t> out;
    out.reserve(clusters_.size());
    for (const Cluster& c : clusters_) out.push_back(c.size());
    return out;
}

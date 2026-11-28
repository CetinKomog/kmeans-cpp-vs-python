// main.cpp — komut satırı programı: veriyi okur, K-Means çalıştırır, sonuçları JSON olarak yazar
//
// Kullanım:
//   kmeans_cpp --data ../data/points_10000.csv [--k 8] [--iters 20] [--seed 42]
//              [--metric euclidean|manhattan] [--dispatch virtual|template|direct]
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#include "DataLoader.hpp"
#include "DispatchVariants.hpp"
#include "DistanceMetric.hpp"
#include "KMeans.hpp"
#include "ResourceUsage.hpp"

namespace {

struct Options {
    std::string data;
    std::size_t k = 8;
    std::size_t iterations = 20;
    std::uint64_t seed = 42;
    std::string metric = "euclidean";
    std::string dispatch = "virtual";
};

Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto value = [&]() -> std::string {
            if (i + 1 >= argc) throw std::invalid_argument("eksik değer: " + a);
            return argv[++i];
        };
        if (a == "--data") o.data = value();
        else if (a == "--k") o.k = std::stoul(value());
        else if (a == "--iters") o.iterations = std::stoul(value());
        else if (a == "--seed") o.seed = std::stoull(value());
        else if (a == "--metric") o.metric = value();
        else if (a == "--dispatch") o.dispatch = value();
        else throw std::invalid_argument("bilinmeyen argüman: " + a);
    }
    if (o.data.empty()) throw std::invalid_argument("--data gerekli");
    return o;
}

// Fabrika fonksiyonu: isimden somut metrik nesnesi üretir, taban sınıf işaretçisi döndürür
std::unique_ptr<DistanceMetric> makeMetric(const std::string& name) {
    if (name == "euclidean") return std::make_unique<EuclideanDistance>();
    if (name == "manhattan") return std::make_unique<ManhattanDistance>();
    throw std::invalid_argument("bilinmeyen metrik: " + name);
}

struct FitResult {
    std::vector<Point> centroids;
    std::vector<std::size_t> sizes;
    double inertia;
};

template <typename Model>
FitResult runModel(Model& model, std::vector<Point>& points, double& fitSeconds) {
    const auto t0 = std::chrono::steady_clock::now();
    model.fit(points);
    const auto t1 = std::chrono::steady_clock::now();
    fitSeconds = std::chrono::duration<double>(t1 - t0).count();
    return {model.centroids(), model.clusterSizes(), model.inertia()};
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Options opt = parseArgs(argc, argv);

        // 1) Dosya okuma süresi (ayrı ölçülür)
        const auto r0 = std::chrono::steady_clock::now();
        std::vector<Point> points = loadPointsCsv(opt.data);
        const auto r1 = std::chrono::steady_clock::now();
        const double readSeconds = std::chrono::duration<double>(r1 - r0).count();

        // 2) Kümeleme (fit) süresi
        double fitSeconds = 0.0;
        FitResult res;
        if (opt.dispatch == "virtual") {
            KMeans model(opt.k, opt.iterations, makeMetric(opt.metric), opt.seed);
            res = runModel(model, points, fitSeconds);
        } else if (opt.dispatch == "template") {
            if (opt.metric == "euclidean") {
                KMeansStatic<EuclideanDistance> model(opt.k, opt.iterations, opt.seed);
                res = runModel(model, points, fitSeconds);
            } else if (opt.metric == "manhattan") {
                KMeansStatic<ManhattanDistance> model(opt.k, opt.iterations, opt.seed);
                res = runModel(model, points, fitSeconds);
            } else {
                throw std::invalid_argument("bilinmeyen metrik: " + opt.metric);
            }
        } else if (opt.dispatch == "direct") {
            if (opt.metric != "euclidean") throw std::invalid_argument("direct yalnızca euclidean destekler");
            KMeansDirect model(opt.k, opt.iterations, opt.seed);
            res = runModel(model, points, fitSeconds);
        } else {
            throw std::invalid_argument("bilinmeyen dispatch: " + opt.dispatch);
        }

#ifdef __OPTIMIZE__
        const bool optimized = true;
#else
        const bool optimized = false;
#endif
        // 3) Sonuçları tek satır JSON olarak yaz (%.17g: double'ı kayıpsız yazdırır)
        std::printf("{\"lang\":\"cpp\",\"n\":%zu,\"k\":%zu,\"iterations\":%zu,\"metric\":\"%s\",\"dispatch\":\"%s\","
                    "\"optimized\":%s,\"read_s\":%.9f,\"fit_s\":%.9f,\"inertia\":%.17g,"
                    "\"sizeof_point\":%zu,\"points_capacity\":%zu,\"peak_rss_bytes\":%zu,\"centroids\":[",
                    points.size(), opt.k, opt.iterations, opt.metric.c_str(), opt.dispatch.c_str(),
                    optimized ? "true" : "false", readSeconds, fitSeconds, res.inertia, sizeof(Point),
                    points.capacity(), peakRssBytes());
        for (std::size_t i = 0; i < res.centroids.size(); ++i) {
            std::printf("%s[%.17g,%.17g]", i ? "," : "", res.centroids[i].x, res.centroids[i].y);
        }
        std::printf("],\"cluster_sizes\":[");
        for (std::size_t i = 0; i < res.sizes.size(); ++i) std::printf("%s%zu", i ? "," : "", res.sizes[i]);
        std::printf("]}\n");
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "HATA: " << e.what() << '\n';
        return 1;
    }
}

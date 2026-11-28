// Lcg.hpp — iki dilde birebir aynı başlangıç merkezlerini seçmek için basit rastgele sayı üreteci
#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <vector>

// 64 bitlik doğrusal eşlik üreteci (Linear Congruential Generator).
// Python tarafında aynı sabitlerle (mod 2^64) birebir aynısı uygulanmıştır.
class Lcg {
public:
    explicit Lcg(std::uint64_t seed) noexcept : state_(seed) {}

    std::uint64_t next() noexcept {
        state_ = state_ * 6364136223846793005ULL + 1442695040888963407ULL;  // taşma = mod 2^64
        return state_ >> 33;
    }

private:
    std::uint64_t state_;
};

// [0, n) aralığından k adet FARKLI indeks seçer (seçim sırası korunur).
inline std::vector<std::size_t> chooseInitialIndices(std::size_t n, std::size_t k, std::uint64_t seed) {
    Lcg rng(seed);
    std::vector<std::size_t> chosen;
    chosen.reserve(k);
    while (chosen.size() < k) {
        const std::size_t idx = static_cast<std::size_t>(rng.next() % n);
        if (std::find(chosen.begin(), chosen.end(), idx) == chosen.end()) {
            chosen.push_back(idx);
        }
    }
    return chosen;
}

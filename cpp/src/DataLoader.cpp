// DataLoader.cpp — CSV okuma
#include "DataLoader.hpp"

#include <cstdlib>
#include <fstream>
#include <stdexcept>

std::vector<Point> loadPointsCsv(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("dosya açılamadı: " + path);

    std::vector<Point> points;
    std::string line;
    std::getline(in, line);  // başlık satırı ("x,y")
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        const char* s = line.c_str();
        char* end = nullptr;
        const double x = std::strtod(s, &end);
        if (end == s || *end != ',') throw std::runtime_error("bozuk satır: " + line);
        const double y = std::strtod(end + 1, nullptr);
        points.emplace_back(x, y);  // nesne doğrudan vektörün içinde (yerinde) oluşturulur
    }
    return points;  // dönüş değeri kopyalanmaz (move / NRVO)
}

// DataLoader.hpp — CSV dosyasından nokta okuma
#pragma once

#include <string>
#include <vector>

#include "Point.hpp"

// "x,y" başlıklı CSV dosyasını okur. Hata durumunda std::runtime_error fırlatır.
// Dosya akışı (std::ifstream) RAII ile yönetilir: fonksiyondan çıkıldığında otomatik kapanır.
std::vector<Point> loadPointsCsv(const std::string& path);

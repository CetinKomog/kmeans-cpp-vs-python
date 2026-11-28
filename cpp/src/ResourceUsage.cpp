// ResourceUsage.cpp — platforma özgü tepe bellek okuma
#include "ResourceUsage.hpp"

#if defined(_WIN32)
#define NOMINMAX
#include <windows.h>
#include <psapi.h>
std::size_t peakRssBytes() {
    PROCESS_MEMORY_COUNTERS pmc;
    if (GetProcessMemoryInfo(GetCurrentProcess(), &pmc, sizeof(pmc))) return pmc.PeakWorkingSetSize;
    return 0;
}
#elif defined(__APPLE__)
#include <sys/resource.h>
std::size_t peakRssBytes() {
    struct rusage ru;
    if (getrusage(RUSAGE_SELF, &ru) == 0) return static_cast<std::size_t>(ru.ru_maxrss);  // macOS: bayt
    return 0;
}
#else  // Linux
#include <fstream>
#include <sstream>
#include <string>
std::size_t peakRssBytes() {
    std::ifstream status("/proc/self/status");
    std::string line;
    while (std::getline(status, line)) {
        if (line.rfind("VmHWM:", 0) == 0) {
            std::istringstream iss(line.substr(6));
            std::size_t kb = 0;
            iss >> kb;
            return kb * 1024;
        }
    }
    return 0;
}
#endif

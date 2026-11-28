// ResourceUsage.hpp — sürecin tepe bellek kullanımını (peak RSS) işletim sisteminden okur
#pragma once

#include <cstddef>

// Sürecin ömrü boyunca ulaştığı en yüksek fiziksel bellek (bayt).
//   Linux  : /proc/self/status içindeki VmHWM ("high water mark")
//   macOS  : getrusage(RUSAGE_SELF).ru_maxrss (bayt)
//   Windows: GetProcessMemoryInfo(...).PeakWorkingSetSize
// Okunamazsa 0 döner.
std::size_t peakRssBytes();

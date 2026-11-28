# C++ K-Means derleme dosyası
#   make            → build/kmeans_O2 ve build/kmeans_O0
#   make clean
CXX      ?= g++
# Windows'ta (MinGW) psapi kütüphanesi gerekir
ifeq ($(OS),Windows_NT)
LIBS := -lpsapi
endif
CXXSTD   := -std=c++17
WARN     := -Wall -Wextra -Wpedantic
INC      := -Iinclude
SRC      := src/main.cpp src/KMeans.cpp src/DataLoader.cpp src/ResourceUsage.cpp
HDR      := $(wildcard include/*.hpp)

all: build/kmeans_O2 build/kmeans_O0

build/kmeans_O2: $(SRC) $(HDR)
	@mkdir -p build
	$(CXX) $(CXXSTD) -O2 $(WARN) $(INC) $(SRC) -o $@ $(LIBS)

build/kmeans_O0: $(SRC) $(HDR)
	@mkdir -p build
	$(CXX) $(CXXSTD) -O0 $(WARN) $(INC) $(SRC) -o $@ $(LIBS)

clean:
	rm -rf build

.PHONY: all clean

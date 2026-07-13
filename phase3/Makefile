CXX ?= g++
CXXFLAGS ?= -O3 -DNDEBUG -std=c++20 -march=native -Wall -Wextra -Wpedantic -Werror
TARGET := build/matrix_benchmark
NOVEC_TARGET := build/matrix_benchmark_novec
SOURCE := src/matrix_benchmark.cpp

.PHONY: all verify clean

all: $(TARGET) $(NOVEC_TARGET)

$(TARGET): $(SOURCE)
	mkdir -p build
	$(CXX) $(CXXFLAGS) $(SOURCE) -o $(TARGET)

$(NOVEC_TARGET): $(SOURCE)
	mkdir -p build
	$(CXX) $(CXXFLAGS) -fno-tree-vectorize -fno-tree-slp-vectorize $(SOURCE) -o $(NOVEC_TARGET)

verify: $(TARGET)
	$(TARGET) --verify --size 64 --block-size 16 --seed 42
	$(NOVEC_TARGET) --verify --size 64 --block-size 16 --seed 42

clean:
	rm -rf build results report/generated

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <limits>
#include <random>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {

using Matrix = std::vector<double>;

struct Options {
    std::string method = "ijk";
    std::size_t size = 512;
    std::size_t block_size = 64;
    std::size_t repetitions = 1;
    std::size_t warmup = 1;
    std::size_t flush_mb = 64;
    std::uint64_t seed = 42;
    bool verify = false;
    bool json = false;
};

std::size_t parse_size(std::string_view text, std::string_view name) {
    std::size_t position = 0;
    const auto value = std::stoull(std::string(text), &position);
    if (position != text.size() || value == 0 || value > std::numeric_limits<std::size_t>::max()) {
        throw std::invalid_argument("Invalid value for " + std::string(name));
    }
    return static_cast<std::size_t>(value);
}

std::size_t parse_nonnegative_size(std::string_view text, std::string_view name) {
    std::size_t position = 0;
    const auto value = std::stoull(std::string(text), &position);
    if (position != text.size() || value > std::numeric_limits<std::size_t>::max()) {
        throw std::invalid_argument("Invalid value for " + std::string(name));
    }
    return static_cast<std::size_t>(value);
}

Options parse_options(int argc, char** argv) {
    Options options;
    for (int index = 1; index < argc; ++index) {
        const std::string argument = argv[index];
        const auto read_value = [&](std::string_view name) -> std::string_view {
            if (index + 1 >= argc) {
                throw std::invalid_argument("Missing value for " + std::string(name));
            }
            return argv[++index];
        };

        if (argument == "--method") {
            options.method = read_value(argument);
        } else if (argument == "--size") {
            options.size = parse_size(read_value(argument), argument);
        } else if (argument == "--block-size") {
            options.block_size = parse_nonnegative_size(read_value(argument), argument);
        } else if (argument == "--repetitions") {
            options.repetitions = parse_size(read_value(argument), argument);
        } else if (argument == "--warmup") {
            options.warmup = parse_size(read_value(argument), argument);
        } else if (argument == "--flush-mb") {
            options.flush_mb = parse_size(read_value(argument), argument);
        } else if (argument == "--seed") {
            options.seed = parse_size(read_value(argument), argument);
        } else if (argument == "--verify") {
            options.verify = true;
        } else if (argument == "--json") {
            options.json = true;
        } else {
            throw std::invalid_argument("Unknown option: " + argument);
        }
    }

    if (options.method != "ijk" && options.method != "ikj" && options.method != "blocked") {
        throw std::invalid_argument("Method must be ijk, ikj, or blocked");
    }
    if (options.method == "blocked" && options.block_size == 0) {
        throw std::invalid_argument("Block size must be positive for the blocked method");
    }
    return options;
}

Matrix make_matrix(std::size_t size, std::mt19937_64& generator) {
    std::uniform_real_distribution<double> distribution(-1.0, 1.0);
    Matrix matrix(size * size);
    for (auto& value : matrix) {
        value = distribution(generator);
    }
    return matrix;
}

void multiply_ijk(const Matrix& left, const Matrix& right, Matrix& output, std::size_t size) {
    std::fill(output.begin(), output.end(), 0.0);
    for (std::size_t row = 0; row < size; ++row) {
        for (std::size_t column = 0; column < size; ++column) {
            double sum = 0.0;
            for (std::size_t inner = 0; inner < size; ++inner) {
                sum += left[row * size + inner] * right[inner * size + column];
            }
            output[row * size + column] = sum;
        }
    }
}

void multiply_ikj(const Matrix& left, const Matrix& right, Matrix& output, std::size_t size) {
    std::fill(output.begin(), output.end(), 0.0);
    for (std::size_t row = 0; row < size; ++row) {
        for (std::size_t inner = 0; inner < size; ++inner) {
            const double left_value = left[row * size + inner];
            for (std::size_t column = 0; column < size; ++column) {
                output[row * size + column] += left_value * right[inner * size + column];
            }
        }
    }
}

void multiply_blocked(
    const Matrix& left,
    const Matrix& right,
    Matrix& output,
    std::size_t size,
    std::size_t block_size
) {
    std::fill(output.begin(), output.end(), 0.0);
    for (std::size_t row_block = 0; row_block < size; row_block += block_size) {
        for (std::size_t inner_block = 0; inner_block < size; inner_block += block_size) {
            for (std::size_t column_block = 0; column_block < size; column_block += block_size) {
                const auto row_end = std::min(row_block + block_size, size);
                const auto inner_end = std::min(inner_block + block_size, size);
                const auto column_end = std::min(column_block + block_size, size);
                for (std::size_t row = row_block; row < row_end; ++row) {
                    for (std::size_t inner = inner_block; inner < inner_end; ++inner) {
                        const double left_value = left[row * size + inner];
                        for (std::size_t column = column_block; column < column_end; ++column) {
                            output[row * size + column] += left_value * right[inner * size + column];
                        }
                    }
                }
            }
        }
    }
}

void multiply(
    const std::string& method,
    const Matrix& left,
    const Matrix& right,
    Matrix& output,
    std::size_t size,
    std::size_t block_size
) {
    if (method == "ijk") {
        multiply_ijk(left, right, output, size);
    } else if (method == "ikj") {
        multiply_ikj(left, right, output, size);
    } else {
        multiply_blocked(left, right, output, size, block_size);
    }
}

void flush_cache(std::vector<std::uint64_t>& buffer) {
    std::uint64_t state = 0;
    for (std::size_t index = 0; index < buffer.size(); index += 8) {
        buffer[index] += index + state;
        state ^= buffer[index];
    }
    if (state == std::numeric_limits<std::uint64_t>::max()) {
        std::cerr << state << '\n';
    }
}

double checksum(const Matrix& matrix) {
    double result = 0.0;
    for (std::size_t index = 0; index < matrix.size(); ++index) {
        result += matrix[index] * static_cast<double>((index % 17) + 1);
    }
    return result;
}

double max_error(const Matrix& expected, const Matrix& actual) {
    double error = 0.0;
    for (std::size_t index = 0; index < expected.size(); ++index) {
        error = std::max(error, std::abs(expected[index] - actual[index]));
    }
    return error;
}

int verify(const Options& options) {
    std::mt19937_64 generator(options.seed);
    const auto left = make_matrix(options.size, generator);
    const auto right = make_matrix(options.size, generator);
    Matrix reference(options.size * options.size);
    Matrix reordered(options.size * options.size);
    Matrix blocked(options.size * options.size);

    multiply_ijk(left, right, reference, options.size);
    multiply_ikj(left, right, reordered, options.size);
    multiply_blocked(left, right, blocked, options.size, options.block_size);

    const auto reordered_error = max_error(reference, reordered);
    const auto blocked_error = max_error(reference, blocked);
    const auto tolerance = 1e-9 * static_cast<double>(options.size);
    const bool passed = reordered_error <= tolerance && blocked_error <= tolerance;

    std::cout << std::setprecision(12)
              << "verification=" << (passed ? "passed" : "failed")
              << " size=" << options.size
              << " block_size=" << options.block_size
              << " ikj_max_error=" << reordered_error
              << " blocked_max_error=" << blocked_error
              << " tolerance=" << tolerance << '\n';
    return passed ? EXIT_SUCCESS : EXIT_FAILURE;
}

int benchmark(const Options& options) {
    if (options.size > std::numeric_limits<std::size_t>::max() / options.size) {
        throw std::overflow_error("Matrix size is too large");
    }

    std::mt19937_64 generator(options.seed);
    const auto left = make_matrix(options.size, generator);
    const auto right = make_matrix(options.size, generator);
    Matrix output(options.size * options.size);
    std::vector<std::uint64_t> flush_buffer(options.flush_mb * 1024ULL * 1024ULL / sizeof(std::uint64_t), 1);

    for (std::size_t iteration = 0; iteration < options.warmup; ++iteration) {
        multiply(options.method, left, right, output, options.size, options.block_size);
    }

    for (std::size_t repetition = 0; repetition < options.repetitions; ++repetition) {
        flush_cache(flush_buffer);
        const auto start = std::chrono::steady_clock::now();
        multiply(options.method, left, right, output, options.size, options.block_size);
        const auto end = std::chrono::steady_clock::now();
        const auto duration = std::chrono::duration<double, std::milli>(end - start).count();
        const auto operations = 2.0 * static_cast<double>(options.size) * static_cast<double>(options.size) * static_cast<double>(options.size);
        const auto gflops = operations / (duration * 1'000'000.0);
        const auto result_checksum = checksum(output);

        if (options.json) {
            std::cout << std::setprecision(12)
                      << "{\"method\":\"" << options.method
                      << "\",\"size\":" << options.size
                      << ",\"block_size\":" << options.block_size
                      << ",\"repetition\":" << repetition
                      << ",\"duration_ms\":" << duration
                      << ",\"gflops\":" << gflops
                      << ",\"checksum\":" << result_checksum << "}\n";
        } else {
            std::cout << std::setprecision(12)
                      << "method=" << options.method
                      << " size=" << options.size
                      << " block_size=" << options.block_size
                      << " repetition=" << repetition
                      << " duration_ms=" << duration
                      << " gflops=" << gflops
                      << " checksum=" << result_checksum << '\n';
        }
    }
    return EXIT_SUCCESS;
}

}

int main(int argc, char** argv) {
    try {
        const auto options = parse_options(argc, argv);
        return options.verify ? verify(options) : benchmark(options);
    } catch (const std::exception& error) {
        std::cerr << "error=" << error.what() << '\n';
        return EXIT_FAILURE;
    }
}

# Phase 3 Report Guide

## Title

Matrix Multiplication Loop Order, Cache Locality, and Performance Improvement

## Abstract

State the tested CPU, the three implementations, the largest measured speedup, and the counter evidence in one short paragraph.

## 1. System and reproducibility

Copy the CPU, operating system, compiler, logical CPU count, and cache table from `generated/RESULTS.md`. Include the complete experiment command and state whether CPU pinning was used.

## 2. Observation

Insert `runtime_vs_size.png`, `speedup_vs_size.png`, and the timing table. Explain when the performance gap becomes visible and how it changes as the matrix working set grows.

## 3. Architectural hypothesis

The baseline `ijk` loop reads matrix B by columns. Consecutive accesses are separated by `N * 8` bytes. Most bytes loaded in each cache line are not reused immediately. The `ikj` loop reads rows of B and C sequentially. The blocked version limits active data to smaller tiles.

State the expected counter pattern before examining the measurements:

- Lower cache and L1 load miss rates for the improved methods.
- Fewer cycles for the same matrix size.
- Higher IPC for the improved methods.
- Similar branch miss rates across methods.

## 4. Controlled experiment

Explain that all methods use identical generated matrices, dimensions, arithmetic work, compiler settings, seed, warm-up count, repetition count, and cache-flush policy. The changed variables are loop order and block size.

Report medians and standard deviations. Explain why repeated measurements and medians reduce the influence of interrupts and operating-system noise.

## 5. Competing hypotheses

### 5.1 Branch prediction

Use branch counts and branch miss rates from `perf_derived.csv`. Reject branch prediction as the main cause only if branch behavior is similar while cache behavior and runtime differ strongly.

### 5.2 Compiler vectorization

Use `vectorization_control.csv` and `vectorization_control.png`. The control binary disables GCC loop and SLP vectorization. If the improved loop order remains faster, locality has an independent effect. Also report how much SIMD contributes through `vectorization_gain`.

## 6. Hardware counter evidence

Insert the IPC, cache miss, L1 load miss, and branch miss table from `generated/RESULTS.md`. Keep the raw `perf` files with the submission. Explain unsupported events instead of replacing them with estimates.

## 7. Improvement

Compare `ijk`, `ikj`, and `blocked`. Report time, GFLOP/s, speedup, IPC, and miss-rate changes. If `ikj` is faster than `blocked`, explain that blocking overhead can exceed its reuse benefit when the active matrices already fit in a higher cache level.

## 8. Block-size experiment and Phase 1 connection

Insert `block_size_sweep.png`. Calculate each three-tile working set with:

```text
3 * block_size * block_size * 8 bytes
```

Compare these values with the L1, L2, and LLC capacities measured in Phase 1. Explain whether the fastest block size is consistent with those capacities.

The current `mohammadmehdi42189/1` repository does not contain the memory-hierarchy experiment required by the provided project PDF. Do not claim a Phase 1 numerical connection until correct cache measurements are available.

## 9. Limitations

Discuss frequency scaling, thermal throttling, background activity, virtual machines, shared processors, unavailable hardware counters, compiler differences, and the limits of testing one CPU.

## 10. Conclusion

State whether the locality hypothesis was supported, which competing hypotheses were rejected, which implementation was best, and the measured improvement. Use only numbers collected on the student's own processor.

## AI disclosure

AI tools were used to help design and implement the reproducible experiment. All measurements, counter outputs, plots, and final interpretations were verified by the student.

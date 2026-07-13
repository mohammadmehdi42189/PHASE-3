# Phase 3 - Matrix Locality Investigation

## Goal

This experiment studies a non-obvious performance effect: changing only the loop order of matrix multiplication can change execution time by several times.

The project follows the required scientific method:

1. Reproduce the performance difference with repeated timing measurements.
2. Propose cache locality as the architectural hypothesis.
3. Keep the data, operation count, compiler, seed, and measurement policy controlled.
4. Measure hardware counters with Linux `perf`.
5. Compare cache evidence with branch prediction evidence.
6. Disable compiler vectorization to test SIMD as a competing explanation.
7. Improve the baseline with loop reordering and cache blocking.
8. Connect the best block size and working set to Phase 1 cache measurements.

## Implemented versions

| Method | Loop order | Purpose |
| --- | --- | --- |
| `ijk` | row, column, inner | Baseline with column-wise reads from matrix B |
| `ikj` | row, inner, column | Improved sequential access to B and C |
| `blocked` | tiled `ikj` | Improved cache reuse with configurable tiles |

All versions compute the same matrix product. `make verify` checks their numerical results.

## Requirements

- Linux is recommended for hardware counters.
- A C++20 compiler such as GCC 11 or newer.
- GNU Make.
- Python 3.10 or newer.
- `perf` with permission to read hardware counters.

Install the Python packages:

```bash
python3 -m pip install -r requirements.txt
```

On Ubuntu, install the native tools if needed:

```bash
sudo apt update
sudo apt install build-essential linux-tools-common linux-tools-generic
```

## Build and verify

```bash
make
make verify
```

## Run the complete experiment

```bash
python3 scripts/run_experiment.py --perf auto
python3 scripts/analyze_results.py
```

The default experiment uses matrix sizes `256`, `512`, `768`, and `1024`, five timing repetitions, one warm-up run, and block sizes `16`, `32`, `64`, and `128`.

For more stable data, pin the process to one logical CPU:

```bash
python3 scripts/run_experiment.py --cpu 2 --perf on
python3 scripts/analyze_results.py
```

Use a quiet machine, close background applications, connect a laptop to power, and keep the same power mode for every run.

## Connect Phase 1 results

If Phase 1 produced a JSON, CSV, or text file with measured cache capacities, attach it to the system metadata:

```bash
python3 scripts/run_experiment.py --phase1-cache ../phase1/results/cache_sizes.csv --perf on
```

The relevant comparison is:

```text
tile working set = 3 * block_size * block_size * 8 bytes
```

Compare this value with the L1 and L2 capacities measured in Phase 1. The best block size should keep useful tiles close to one of those cache capacities without exceeding it too much.

The current repository `mohammadmehdi42189/1` contains a sign-language dataset pipeline and does not currently produce cache measurements. The `phase3/` directory is isolated, so it still merges safely. A future correct architecture Phase 1 result file can be passed with `--phase1-cache` without changing Phase 3 code.

## Hardware counter permission

Test access with:

```bash
perf stat -e cycles,instructions,cache-references,cache-misses,branches,branch-misses -- true
```

If access is denied, inspect:

```bash
cat /proc/sys/kernel/perf_event_paranoid
```

Use the least privileged policy allowed by your system administrator. Do not submit timing-only results because Phase 3 requires hardware counter evidence.

## Outputs

The runner creates:

```text
results/timings.csv
results/perf.csv
results/perf_raw/
results/perf_status.json
results/system.json
```

The analyzer creates:

```text
report/generated/RESULTS.md
report/generated/summary.csv
report/generated/perf_derived.csv
report/generated/runtime_vs_size.png
report/generated/speedup_vs_size.png
report/generated/gflops_vs_size.png
report/generated/block_size_sweep.png
report/generated/vectorization_control.png
report/generated/vectorization_control.csv
```

Keep the raw files for reproducibility. The generated report includes the observation, hypothesis, controlled test, competing explanation, improvement, Phase 1 connection, and AI-use disclosure required by the project.

## Useful commands

Run a fast local check without `perf`:

```bash
python3 scripts/run_experiment.py --sizes 64 128 --repeats 2 --perf off --flush-mb 4
python3 scripts/analyze_results.py
```

Run only selected methods:

```bash
python3 scripts/run_experiment.py --methods ijk ikj --sizes 256 512 1024 --perf on
```

Run all automated tests:

```bash
python3 -m unittest discover -s tests -v
```

Clean generated files:

```bash
make clean
```

## Submission checklist

- Run the experiment on the student's own processor.
- Keep the exact CPU model and cache information in `system.json`.
- Include raw timing data and raw `perf` output.
- Include timing, speedup, throughput, and block-size figures.
- Use counter values to support the cache locality hypothesis.
- Compare branch miss rates to reject branch prediction as the main cause.
- Use the non-vectorized control to separate locality from SIMD effects.
- Compare the best tile working set with Phase 1 cache measurements.
- Explain any noisy or unsupported counter.
- Include both baseline and improved source code.
- State that AI tools helped with experiment design and implementation.

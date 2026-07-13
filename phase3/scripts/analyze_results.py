import argparse
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "build" / "matplotlib"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-dir", type=Path, default=ROOT / "results")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "report" / "generated")
    return parser.parse_args()


def method_label(row):
    if row["method"] == "blocked":
        return f"blocked-{int(row['block_size'])}"
    return row["method"]


def summarize_timings(timings):
    primary = timings[timings["experiment"] == "primary"].copy()
    summary = (
        primary.groupby(["method", "size", "block_size"], as_index=False)
        .agg(
            runs=("duration_ms", "count"),
            mean_ms=("duration_ms", "mean"),
            median_ms=("duration_ms", "median"),
            std_ms=("duration_ms", "std"),
            min_ms=("duration_ms", "min"),
            median_gflops=("gflops", "median"),
        )
    )
    baseline = summary[summary["method"] == "ijk"][["size", "median_ms"]].rename(columns={"median_ms": "ijk_median_ms"})
    summary = summary.merge(baseline, on="size", how="left")
    summary["speedup_vs_ijk"] = summary["ijk_median_ms"] / summary["median_ms"]
    summary["label"] = summary.apply(method_label, axis=1)
    return summary


def save_line_plot(summary, value, ylabel, path):
    fig, axis = plt.subplots(figsize=(8, 5))
    for label, group in summary.groupby("label"):
        ordered = group.sort_values("size")
        axis.plot(ordered["size"], ordered[value], marker="o", label=label)
    axis.set_xlabel("Matrix size N")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.3)
    axis.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)


def save_block_plot(timings, path):
    sweep = timings[timings["experiment"] == "block_sweep"].copy()
    primary_blocked = timings[(timings["experiment"] == "primary") & (timings["method"] == "blocked")]
    if not primary_blocked.empty:
        largest = primary_blocked[primary_blocked["size"] == primary_blocked["size"].max()]
        sweep = pd.concat([sweep, largest], ignore_index=True)
    if sweep.empty:
        return False
    summary = sweep.groupby(["size", "block_size"], as_index=False)["duration_ms"].median().sort_values("block_size")
    fig, axis = plt.subplots(figsize=(8, 5))
    for size, group in summary.groupby("size"):
        axis.plot(group["block_size"], group["duration_ms"], marker="o", label=f"N={size}")
    axis.set_xlabel("Block size")
    axis.set_ylabel("Median time (ms)")
    axis.grid(True, alpha=0.3)
    axis.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)
    return True


def summarize_novec(path, summary):
    if not path.exists():
        return pd.DataFrame()
    novec = pd.read_csv(path)
    control = (
        novec.groupby(["method", "size", "block_size"], as_index=False)
        .agg(novec_median_ms=("duration_ms", "median"), novec_median_gflops=("gflops", "median"))
    )
    vectorized = summary[["method", "size", "block_size", "median_ms", "median_gflops"]]
    control = control.merge(vectorized, on=["method", "size", "block_size"], how="left")
    baseline = control[control["method"] == "ijk"][["size", "novec_median_ms"]].rename(columns={"novec_median_ms": "novec_ijk_ms"})
    control = control.merge(baseline, on="size", how="left")
    control["novec_speedup_vs_ijk"] = control["novec_ijk_ms"] / control["novec_median_ms"]
    control["vectorization_gain"] = control["novec_median_ms"] / control["median_ms"]
    control["label"] = control.apply(method_label, axis=1)
    return control


def save_novec_plot(control, path):
    if control.empty:
        return False
    ordered = control.sort_values("novec_median_ms")
    positions = list(range(len(ordered)))
    width = 0.38
    fig, axis = plt.subplots(figsize=(8, 5))
    axis.bar([position - width / 2 for position in positions], ordered["median_ms"], width=width, label="Vectorized")
    axis.bar([position + width / 2 for position in positions], ordered["novec_median_ms"], width=width, label="Vectorization disabled")
    axis.set_xticks(positions, ordered["label"])
    axis.set_ylabel("Median time (ms)")
    axis.grid(True, axis="y", alpha=0.3)
    axis.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)
    return True


def summarize_perf(path):
    if not path.exists():
        return pd.DataFrame()
    perf = pd.read_csv(path)
    numeric = [column for column in perf.columns if column not in ["experiment", "method"]]
    for column in numeric:
        perf[column] = pd.to_numeric(perf[column], errors="coerce")
    if {"instructions", "cycles"}.issubset(perf.columns):
        perf["ipc"] = perf["instructions"] / perf["cycles"]
    if {"cache-misses", "cache-references"}.issubset(perf.columns):
        perf["cache_miss_rate"] = perf["cache-misses"] / perf["cache-references"]
    if {"branch-misses", "branches"}.issubset(perf.columns):
        perf["branch_miss_rate"] = perf["branch-misses"] / perf["branches"]
    if {"L1-dcache-load-misses", "L1-dcache-loads"}.issubset(perf.columns):
        perf["l1_load_miss_rate"] = perf["L1-dcache-load-misses"] / perf["L1-dcache-loads"]
    return perf


def markdown_table(frame, columns):
    selected = frame[columns].copy()
    for column in selected.select_dtypes(include="number").columns:
        selected[column] = selected[column].map(lambda value: "" if pd.isna(value) else f"{value:.4f}")
    headers = "| " + " | ".join(columns) + " |"
    divider = "| " + " | ".join(["---"] * len(columns)) + " |"
    rows = ["| " + " | ".join(map(str, row)) + " |" for row in selected.itertuples(index=False, name=None)]
    return "\n".join([headers, divider, *rows])


def cache_markdown(system):
    caches = system.get("caches", [])
    if not caches:
        return "Cache information was not available on this system."
    frame = pd.DataFrame(caches)
    columns = [column for column in ["level", "type", "size", "line_size", "ways", "sets", "shared_cpu_list"] if column in frame.columns]
    return markdown_table(frame, columns)


def write_report(output_dir, summary, perf, control, system, has_block_plot, has_novec_plot):
    fastest = summary.loc[summary.groupby("size")["median_ms"].idxmin()].sort_values("size")
    largest_size = int(summary["size"].max())
    largest = summary[summary["size"] == largest_size].sort_values("median_ms")
    best = largest.iloc[0]
    report = [
        "# Generated Phase 3 Results",
        "",
        "## Test system",
        "",
        f"CPU: {system.get('cpu_model', 'unknown')}",
        "",
        f"Operating system: {system.get('operating_system', 'unknown')}",
        "",
        cache_markdown(system),
        "",
        "## Timing summary",
        "",
        markdown_table(summary.sort_values(["size", "median_ms"]), ["size", "label", "runs", "median_ms", "std_ms", "median_gflops", "speedup_vs_ijk"]),
        "",
        "## Main observation",
        "",
        f"At N={largest_size}, {best['label']} was the fastest measured method. Its median time was {best['median_ms']:.3f} ms and its speedup over ijk was {best['speedup_vs_ijk']:.3f}x.",
        "",
        "The expected architectural cause is better spatial and temporal locality. The ijk order reads matrix B by columns, while ikj and blocked read useful adjacent values from cache lines.",
        "",
        "## Controlled test",
        "",
        "The methods use the same matrices, arithmetic operation count, compiler, seed, warm-up count, and cache-flush policy. Only loop order and blocking change.",
        "",
        "## Competing explanation",
        "",
        "A competing explanation is branch prediction. Compare branch_miss_rate with cache_miss_rate and l1_load_miss_rate. If runtime follows cache misses while branch miss rates remain similar, the branch explanation is rejected.",
        "",
        "A second competing explanation is compiler vectorization. The non-vectorized control compiles the same source with GCC vectorization disabled. If ikj remains faster than ijk, locality has an effect independent of SIMD.",
        "",
        "## Vectorization control",
        "",
    ]
    if control.empty:
        report.append("The non-vectorized control was not collected.")
    else:
        report.append(markdown_table(control, ["size", "label", "median_ms", "novec_median_ms", "vectorization_gain", "novec_speedup_vs_ijk"]))
    report.extend([
        "",
        "## Hardware counters",
        "",
    ])
    if perf.empty:
        report.append("Hardware counters were not collected. Run the experiment on Linux with perf access before submission.")
    else:
        perf_columns = [column for column in ["method", "size", "block_size", "ipc", "cache_miss_rate", "l1_load_miss_rate", "branch_miss_rate", "cycles", "instructions"] if column in perf.columns]
        report.append(markdown_table(perf, perf_columns))
    report.extend(
        [
            "",
            "## Improvement",
            "",
            "The ikj method changes the loop order so matrix B and output rows are traversed sequentially. The blocked method also keeps smaller matrix tiles active in cache. The timing and counter tables quantify the improvement.",
            "",
            "## Phase 1 connection",
            "",
            "Compare the working-set sizes and the best block size with the L1, L2, and LLC capacities measured in Phase 1. A block uses about 3 * block_size^2 * 8 bytes for three double-precision tiles.",
            "",
            "## Figures",
            "",
            "![Runtime](runtime_vs_size.png)",
            "",
            "![Speedup](speedup_vs_size.png)",
            "",
            "![Throughput](gflops_vs_size.png)",
        ]
    )
    if has_block_plot:
        report.extend(["", "![Block size sweep](block_size_sweep.png)"])
    if has_novec_plot:
        report.extend(["", "![Vectorization control](vectorization_control.png)"])
    report.extend(
        [
            "",
            "## Result integrity",
            "",
            "These results must be generated on the student's own processor. Keep timings.csv, perf.csv, perf_raw, system.json, and the exact command used for reproduction.",
            "",
            "AI tools were used to help design and implement the reproducible experiment. All measurements and final interpretations must be verified by the student.",
        ]
    )
    (output_dir / "RESULTS.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    fastest.to_csv(output_dir / "fastest_by_size.csv", index=False)


def main():
    args = parse_args()
    args.results_dir = args.results_dir.resolve()
    args.output_dir = args.output_dir.resolve()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    timings_path = args.results_dir / "timings.csv"
    if not timings_path.exists():
        raise FileNotFoundError(f"Timing data not found: {timings_path}")
    timings = pd.read_csv(timings_path)
    summary = summarize_timings(timings)
    summary.to_csv(args.output_dir / "summary.csv", index=False)
    save_line_plot(summary, "median_ms", "Median time (ms)", args.output_dir / "runtime_vs_size.png")
    save_line_plot(summary, "speedup_vs_ijk", "Speedup over ijk", args.output_dir / "speedup_vs_size.png")
    save_line_plot(summary, "median_gflops", "Median GFLOP/s", args.output_dir / "gflops_vs_size.png")
    has_block_plot = save_block_plot(timings, args.output_dir / "block_size_sweep.png")
    control = summarize_novec(args.results_dir / "novec_timings.csv", summary)
    if not control.empty:
        control.to_csv(args.output_dir / "vectorization_control.csv", index=False)
    has_novec_plot = save_novec_plot(control, args.output_dir / "vectorization_control.png")
    perf = summarize_perf(args.results_dir / "perf.csv")
    if not perf.empty:
        perf.to_csv(args.output_dir / "perf_derived.csv", index=False)
    system_path = args.results_dir / "system.json"
    system = json.loads(system_path.read_text(encoding="utf-8")) if system_path.exists() else {}
    write_report(args.output_dir, summary, perf, control, system, has_block_plot, has_novec_plot)
    print(f"report={args.output_dir / 'RESULTS.md'}")


if __name__ == "__main__":
    main()

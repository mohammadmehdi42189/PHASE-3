import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from system_info import collect_system_info


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BINARY = ROOT / "build" / "matrix_benchmark"
DEFAULT_NOVEC_BINARY = ROOT / "build" / "matrix_benchmark_novec"
DEFAULT_RESULTS = ROOT / "results"
PERF_EVENTS = [
    "cycles",
    "instructions",
    "cache-references",
    "cache-misses",
    "branches",
    "branch-misses",
    "L1-dcache-loads",
    "L1-dcache-load-misses",
]


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, default=DEFAULT_BINARY)
    parser.add_argument("--novec-binary", type=Path, default=DEFAULT_NOVEC_BINARY)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--sizes", type=int, nargs="+", default=[256, 512, 768, 1024])
    parser.add_argument("--methods", nargs="+", choices=["ijk", "ikj", "blocked"], default=["ijk", "ikj", "blocked"])
    parser.add_argument("--block-sizes", type=int, nargs="+", default=[16, 32, 64, 128])
    parser.add_argument("--primary-block-size", type=int, default=64)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--flush-mb", type=int, default=64)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--perf", choices=["auto", "on", "off"], default="auto")
    parser.add_argument("--novec", choices=["auto", "on", "off"], default="auto")
    parser.add_argument("--perf-size", type=int)
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--phase1-cache", type=Path)
    return parser.parse_args()


def run_checked(command, capture=True):
    return subprocess.run(command, check=True, text=True, capture_output=capture)


def ensure_binary(binary):
    if binary.exists():
        return
    run_checked(["make", "-C", str(ROOT)], capture=False)
    if not binary.exists():
        raise FileNotFoundError(f"Benchmark binary not found: {binary}")


def command_for(args, method, size, block_size, repetitions=1, binary=None):
    command = [
        str(binary or args.binary),
        "--method",
        method,
        "--size",
        str(size),
        "--block-size",
        str(block_size),
        "--repetitions",
        str(repetitions),
        "--warmup",
        str(args.warmup),
        "--flush-mb",
        str(args.flush_mb),
        "--seed",
        str(args.seed),
        "--json",
    ]
    if args.cpu is not None:
        taskset = shutil.which("taskset")
        if taskset is None:
            raise RuntimeError("taskset is required when --cpu is used")
        command = [taskset, "-c", str(args.cpu), *command]
    return command


def experiment_cases(args):
    cases = []
    for size in args.sizes:
        for method in args.methods:
            block_size = args.primary_block_size if method == "blocked" else 0
            cases.append((method, size, block_size, "primary"))
    if "blocked" in args.methods:
        sweep_size = max(args.sizes)
        for block_size in args.block_sizes:
            if block_size != args.primary_block_size:
                cases.append(("blocked", sweep_size, block_size, "block_sweep"))
    return cases


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def collect_timings(args, cases):
    rows = []
    for method, size, block_size, experiment in cases:
        result = run_checked(command_for(args, method, size, block_size, args.repeats))
        for line in result.stdout.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            row["experiment"] = experiment
            rows.append(row)
            print(
                f"timing method={method} size={size} block_size={block_size} "
                f"repetition={row['repetition']} duration_ms={row['duration_ms']:.3f}"
            )
    write_csv(
        args.results_dir / "timings.csv",
        rows,
        ["experiment", "method", "size", "block_size", "repetition", "duration_ms", "gflops", "checksum"],
    )
    return rows


def collect_novec_timings(args, cases):
    if args.novec == "off":
        return []
    if not args.novec_binary.exists():
        if args.novec == "on":
            raise FileNotFoundError(f"Non-vectorized binary not found: {args.novec_binary}")
        print("non-vectorized control skipped: binary was not found")
        return []
    control_size = max(args.sizes)
    selected = [case for case in cases if case[1] == control_size and case[3] == "primary"]
    rows = []
    for method, size, block_size, experiment in selected:
        result = run_checked(command_for(args, method, size, block_size, args.repeats, args.novec_binary))
        for line in result.stdout.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            row["experiment"] = experiment
            rows.append(row)
            print(
                f"novec method={method} size={size} block_size={block_size} "
                f"repetition={row['repetition']} duration_ms={row['duration_ms']:.3f}"
            )
    write_csv(
        args.results_dir / "novec_timings.csv",
        rows,
        ["experiment", "method", "size", "block_size", "repetition", "duration_ms", "gflops", "checksum"],
    )
    return rows


def perf_is_available():
    perf = shutil.which("perf")
    if perf is None:
        return False, "perf executable was not found"
    probe = subprocess.run(
        [perf, "stat", "-e", "cycles", "--", "true"],
        text=True,
        capture_output=True,
    )
    if probe.returncode != 0:
        message = probe.stderr.strip().splitlines()
        return False, message[-1] if message else "perf cannot access hardware counters"
    return True, "available"


def supported_perf_events():
    perf = shutil.which("perf")
    supported = []
    rejected = {}
    for event in PERF_EVENTS:
        probe = subprocess.run(
            [perf, "stat", "-e", event, "--", "true"],
            text=True,
            capture_output=True,
        )
        if probe.returncode == 0:
            supported.append(event)
        else:
            lines = probe.stderr.strip().splitlines()
            rejected[event] = lines[-1] if lines else "unsupported"
    return supported, rejected


def parse_perf_output(text):
    values = {}
    for line in text.splitlines():
        fields = line.split(";")
        if len(fields) < 3:
            continue
        raw_value = fields[0].strip()
        event = fields[2].strip().split(":", 1)[0]
        if event not in PERF_EVENTS or raw_value.startswith("<"):
            continue
        try:
            values[event] = float(raw_value.replace(" ", ""))
        except ValueError:
            continue
    return values


def collect_perf(args, cases):
    available, reason = perf_is_available()
    if args.perf == "off" or not available:
        status = {"requested": args.perf, "available": available, "reason": reason, "supported_events": [], "rejected_events": {}}
        (args.results_dir / "perf_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
        if args.perf == "on" and not available:
            raise RuntimeError(reason)
        print(f"perf skipped: {reason if args.perf != 'off' else 'disabled'}")
        return []

    events, rejected = supported_perf_events()
    status = {"requested": args.perf, "available": available, "reason": reason, "supported_events": events, "rejected_events": rejected}
    (args.results_dir / "perf_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    if not events:
        if args.perf == "on":
            raise RuntimeError("No requested hardware events are supported")
        print("perf skipped: no requested hardware events are supported")
        return []

    perf_size = args.perf_size or max(args.sizes)
    selected = [case for case in cases if case[1] == perf_size and case[3] == "primary"]
    raw_dir = args.results_dir / "perf_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for method, size, block_size, experiment in selected:
        command = [
            shutil.which("perf"),
            "stat",
            "--no-big-num",
            "-x",
            ";",
            "-e",
            ",".join(events),
            "--",
            *command_for(args, method, size, block_size, 1),
        ]
        result = subprocess.run(command, text=True, capture_output=True)
        raw_path = raw_dir / f"{method}_n{size}_b{block_size}.txt"
        raw_path.write_text(result.stderr, encoding="utf-8")
        if result.returncode != 0:
            raise RuntimeError(f"perf failed for {method}: {result.stderr.strip()}")
        values = parse_perf_output(result.stderr)
        row = {"experiment": experiment, "method": method, "size": size, "block_size": block_size, **values}
        rows.append(row)
        print(f"perf method={method} size={size} events={len(values)}")

    fieldnames = ["experiment", "method", "size", "block_size", *PERF_EVENTS]
    write_csv(args.results_dir / "perf.csv", rows, fieldnames)
    return rows


def save_metadata(args):
    info = collect_system_info()
    info["command"] = sys.argv
    info["environment"] = {
        "compiler": subprocess.run(["g++", "--version"], text=True, capture_output=True).stdout.splitlines()[0],
        "perf": subprocess.run(["perf", "--version"], text=True, capture_output=True).stdout.strip() if shutil.which("perf") else None,
    }
    if args.phase1_cache:
        info["phase1_cache_source"] = str(args.phase1_cache.resolve())
        info["phase1_cache_data"] = args.phase1_cache.read_text(encoding="utf-8")
    args.results_dir.mkdir(parents=True, exist_ok=True)
    (args.results_dir / "system.json").write_text(json.dumps(info, indent=2), encoding="utf-8")


def main():
    args = parse_args()
    args.binary = args.binary.resolve()
    args.novec_binary = args.novec_binary.resolve()
    args.results_dir = args.results_dir.resolve()
    if any(value <= 0 for value in [*args.sizes, *args.block_sizes, args.primary_block_size, args.repeats, args.warmup, args.flush_mb]):
        raise ValueError("Sizes, counts, and memory values must be positive")
    ensure_binary(args.binary)
    run_checked([str(args.binary), "--verify", "--size", "64", "--block-size", "16", "--seed", str(args.seed)], capture=False)
    save_metadata(args)
    cases = experiment_cases(args)
    collect_timings(args, cases)
    collect_novec_timings(args, cases)
    collect_perf(args, cases)
    print(f"results={args.results_dir}")


if __name__ == "__main__":
    main()

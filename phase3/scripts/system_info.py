import json
import os
import platform
from pathlib import Path


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None


def cpu_model():
    cpuinfo = read_text("/proc/cpuinfo")
    if cpuinfo:
        for line in cpuinfo.splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or "unknown"


def cache_info():
    caches = []
    root = Path("/sys/devices/system/cpu/cpu0/cache")
    if not root.exists():
        return caches
    for entry in sorted(root.glob("index*")):
        caches.append(
            {
                "level": read_text(entry / "level"),
                "type": read_text(entry / "type"),
                "size": read_text(entry / "size"),
                "line_size": read_text(entry / "coherency_line_size"),
                "ways": read_text(entry / "ways_of_associativity"),
                "sets": read_text(entry / "number_of_sets"),
                "shared_cpu_list": read_text(entry / "shared_cpu_list"),
            }
        )
    return caches


def collect_system_info():
    return {
        "cpu_model": cpu_model(),
        "architecture": platform.machine(),
        "operating_system": platform.platform(),
        "kernel": platform.release(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "caches": cache_info(),
    }


def main():
    print(json.dumps(collect_system_info(), indent=2))


if __name__ == "__main__":
    main()

# Computer Architecture Project - Phase 3

This repository contains a complete and reproducible Phase 3 experiment about matrix multiplication loop order and cache locality.

The implementation is isolated inside `phase3/`. It can be merged into the Phase 1 repository without replacing its current files.

## Quick start

```bash
cd phase3
make
make verify
python3 -m pip install -r requirements.txt
python3 scripts/run_experiment.py --perf auto
python3 scripts/analyze_results.py
```

Read [`phase3/README.md`](phase3/README.md) for the full workflow.

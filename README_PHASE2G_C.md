# Phase 2G-C — counterexample-search benchmark design

Development-only **draft**, not authorization to run new candidate code, generate model samples, open validation/heldout data or modify V3/Phase 2F evidence. The eight known synthetic mutants and their witnesses are calibration-only; the scored fault cohort begins **empty**.

## Installation on the research Mac

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2g_c_benchmark_design_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2G_C_V1.txt
```

## Full workflow

```bash
.venv/bin/python -m unittest -v test_phase2g_c_build_v1
.venv/bin/python phase2g_c_build_v1.py --preflight
.venv/bin/python phase2g_c_build_v1.py --create
.venv/bin/python phase2g_c_build_v1.py --verify
.venv/bin/python phase2g_c_build_v1.py --snapshot
```

- `--preflight`: read-only verifies nine pinned Phase 2F/2G inputs, eight PASS outcomes, eight witness task IDs, and the hashes of all 12 previously snapshotted calibration source files.
- `--create`: creates five new draft design documents exclusively under `results/phase2g`, using no-clobber writes.
- `--verify`: rechecks source hashes, output hashes, separation constraints, and budget arithmetic.
- `--snapshot`: copies eight design/source artifacts into a new independent local evidence directory at `~/ResearchEvidence/phase2g_c_benchmark_design_v1`, writes a hashed manifest and verifies byte-for-byte copies.

The design proposes four baseline search methods, five paired seeds and 128 candidate calls per fault/method/seed. For 40 prospective faulty programs, 102,400 calls is only a **hypothetical planning estimate**, not authorization. No candidate programs, model requests, Docker containers or blind datasets are accessed.

## Review still needed

Confirm every task-domain grammar against `check_args`, create a prospectively recruited fault cohort with diversity and verification provenance, fix security/cost policy for coverage-based runs, and freeze a task-disjoint blind study before any generalization claims. Any failed step should be preserved for inspection; do not delete an existing run intent or overwrite frozen evidence.

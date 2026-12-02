# Phase 2H-A: prospective acquisition-registry design (version 1)

## What this is

Research project: **Learning to Find Failures: Adaptive Counterexample Search for LLM-Generated Programs**.

This package establishes an **offline, write-once registry DESIGN**. It does **not** acquire programs, make model calls, execute oracles, run Docker, analyze held-out/validation tasks, confirm any new faults, freeze a scored benchmark, or change V3/Phase 2F/Phase 2G evidence. It explicitly blocks the `--acquire` and `--freeze` options.

The Phase 2G-D predecessor reports 8 reviewed tasks, 24 validated boundary categories, five exact overlaps of known calibration witnesses with older seeded inputs, 0 scored faults, and no recruitment authorization. These facts are pinned by source and evidence digests and checked in the Phase 2H-A preflight.

## Installation in the VS Code project (Mac)

1. Download `phase2h_a_acquisition_registry_design_v1.zip` to `~/Downloads`.
2. In VS Code's terminal:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_a_acquisition_registry_design_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_A_V1.txt
.venv/bin/python -m unittest -v test_phase2h_a_design_v1
.venv/bin/python phase2h_a_design_v1.py --preflight
```

3. Only if tests/preflight succeed:

```bash
.venv/bin/python phase2h_a_design_v1.py --create
.venv/bin/python phase2h_a_design_v1.py --verify
.venv/bin/python phase2h_a_design_v1.py --snapshot
```

**Do not repeat `--create` or `--snapshot`.** Existing outputs are never overwritten. Preserve errors and do not delete intents/evidence to force a retry.

## Files in this package

- `phase2h_a_registry_v1.py`: pure in-memory intake schema, SHA-256/AST fingerprinting (without importing/executing candidate code), unsuccessful-attempt retention, duplicate counts, and explicit absence of scoring privileges.
- `phase2h_a_design_v1.py`: content-addressed predecessor preflight, draft generator, verifier, and evidence snapshotter. Requires the Phase 2G-D predecessor snapshot and verified hash inventory.
- `test_phase2h_a_design_v1.py`: offline unit and synthetic end-to-end integration tests.
- `README_PHASE2H_A.md`: this guide.
- `SHA256SUMS_PHASE2H_A_V1.txt`: package file checksums.

Generated artifacts go to `results/phase2h/`:

- `phase2h_a_acquisition_protocol_draft_v1.json`
- `phase2h_a_candidate_record_schema_v1.json`
- `phase2h_a_empty_cohort_ledger_v1.json`
- `phase2h_a_review_gates_v1.md`
- `phase2h_a_design_manifest_v1.json`

The evidence copy is `~/ResearchEvidence/phase2h_a_acquisition_design_v1/` and includes its own `SNAPSHOT_MANIFEST.json` with per-file hashes. A local snapshot is **not** an immutable or independently attested external backup.

## Research controls

- Proposed origins: prospectively generated LLM code and noncalibration synthetic mutations, reported separately.
- Preserve every future acquisition attempt, including API errors, missing outputs, syntax errors, duplicates and nonfaulty programs; do not select only easy-to-discover faults.
- Exact source hashes and normalized AST hashes are *static duplicate heuristics*, not behavioral-equivalence proofs. Parsing is capped at 128 KiB and does not execute the supplied Python code.
- The eight known Phase 2F synthetic mutants and their witnesses remain calibration-only. Future fault-verification inputs must remain sequestered from scored search methods.
- Model/provider IDs, prompt hashes, costs, sample counts, program-output preservation, sandbox review, and independent verification must be specified and **separately authorized** before actual recruitment.
- Prior method budget of 128 candidate calls × 5 seeds × 4 methods is only a proposal; it does not authorize 102,400 calls or scoring.
- Genuine task-disjoint blind testing needs different tasks, separate access restrictions and an independent approval process. Existing development evidence does not establish task-disjoint generalization.

## Next stage

After this design is snapshotted, separately review an **acquisition-only protocol and authorization**, including exact providers/model revisions (or mutation specs), maximum calls and costs, prompts and sample schedules, and a source-preserving append-only collector. Only then collect new programs; candidate verification and scored search each require their **own** distinct future authorization.

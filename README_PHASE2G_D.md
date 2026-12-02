# Phase 2G-D: research design review (complete offline package)

## Purpose

Resolve the bounded development-domain and previously disclosed calibration
seed overlaps, define reproducible task-specific reference-random/boundary/
mutation generators, and document prospective fault recruitment, cost accounting,
statistical analysis and unfulfilled freeze gates. Design artifacts are drafts.

**Not authorized:** new candidate/oracle/Docker/model executions, validation or
held-out access, changes to V3, Phase 2F re-evaluation, or a claim that the
experiment has been frozen or independently verified.

## Files

- `phase2g_d_generators_v1.py`: pure argument generation and input validity.
- `phase2g_d_protocol_v1.py`: frozen-source checks, static leakage audit,
  deterministic design artifacts, read-only verification, local snapshot.
- `test_phase2g_d_protocol_v1.py`: twelve offline tests, including thousands of
  input-domain samples and 24 independently checked boundary labels.
- `SHA256SUMS_PHASE2G_D_V1.txt`: package integrity check.

## Installation

Copy these files to `/Users/jo/projects/Research` (do not overwrite older
Phase 2F/2G files). Run from the project root:

```
shasum -a 256 -c SHA256SUMS_PHASE2G_D_V1.txt
.venv/bin/python -m unittest -v test_phase2g_d_protocol_v1
.venv/bin/python phase2g_d_protocol_v1.py --preflight
.venv/bin/python phase2g_d_protocol_v1.py --create
.venv/bin/python phase2g_d_protocol_v1.py --verify
.venv/bin/python phase2g_d_protocol_v1.py --snapshot
```

`--create` and `--snapshot` are one-shot, non-overwriting operations. If any
operation fails, retain files and logs rather than deleting/retrying blindly.

`--freeze` intentionally exits without performing a freeze because there are
zero enrolled scored faults, no frozen actual search implementations, and no
secured task-disjoint blind-evaluation task cohort.

## Five design artifacts plus manifest

Created in `results/phase2g/`:

1. `phase2g_d_domain_registry_v1.json`
2. `phase2g_d_leakage_audit_v1.json`
3. `phase2g_d_generator_protocol_v1.json`
4. `phase2g_d_recruitment_and_statistics_v1.json`
5. `phase2g_d_review_gates_v1.md`
6. `phase2g_d_design_manifest_v1.json`

The snapshot is placed at:
`/Users/jo/ResearchEvidence/phase2g_d_protocol_design_v1`.

## Critical methodological rules

1. The prior five exact seeded witnesses are calibration/public development
   evidence. Do not provide their arguments or the old `seed_cases()` to
   scored search implementations. If a valid input is independently sampled
   and happens to collide with one, report the collision; do not selectively
   discard it after observing a failure.
2. `registered_grammar_random` is **not** mathematically uniform over all
   strings/grids/lengths. It is explicitly uniform over separately declared
   grammar choices; for `HumanEval/148` it has finite categorical support
   within the more permissive string domain.
3. The original Phase 2G-C documents are hashed and preserved unchanged;
   the label correction is versioned only in new 2G-D documents.
4. Cost parity requires recording candidate calls, all input proposals, oracle
   calls, CPU/wall time, and instrumentation overhead separately.
5. The final protocol must be frozen *after* prospective cohort recruitment
   under a new authorization and review, but *before* scored method runs.
   Blind task-disjoint evaluation requires a second, separate freeze.
6. The study cannot claim independent external review or model correctness.

## If preflight fails

Do not change source hashes, edit earlier evidence, or rerun completed candidate
batches. Preserve the exact error and investigate source provenance.

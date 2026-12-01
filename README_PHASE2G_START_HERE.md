# Phase 2G — Oracle and fault registry starter v1

This is the **first engineering deliverable** after the fully audited Phase 2F experiment.
It does not ask a model to produce new candidates, execute generated code, or
access official validation/held-out splits. It makes an explicit distinction
between (a) the eight handwritten mutant controls in the 2F project and
(b) verified real LLM-program defects, which are **not yet established**.

## 1. Install in the existing Mac Research project

Download the ZIP. In Terminal:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2g_fault_registry_starter_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2G_STARTER_V1.txt
```

`unzip -n` does not overwrite existing files. Stop if the checksum reports a failure.

## 2. Run offline unit tests

```bash
.venv/bin/python test_phase2g_prepare_fault_registry_v1.py
```

These tests use only temporary fixtures and do not inspect project evidence or
import/execute model-generated programs.

## 3. Audit Phase 2F provenance + static oracle source (read-only)

```bash
.venv/bin/python phase2g_prepare_fault_registry_v1.py --preflight
```

The preflight verifies frozen Phase 2F summary and acquisition manifest hashes,
all 147 referenced acquisition artifacts, all eight report/intent pairs, the
cohort evaluator hash, and the locally preserved evaluation summary. It parses
only the *source text* of the existing 2F dual oracles and synthetic mutant
controls. Python AST parsing does not import or execute these modules.

## 4. Create the draft review material

```bash
.venv/bin/python phase2g_prepare_fault_registry_v1.py --create-draft
```

If no output files exist, this creates exclusively:

- `results/phase2g/phase2g_oracle_fault_registry_draft_v1.json`
- `results/phase2g/phase2g_oracle_review_checklist_v1.md`

The command prints SHA-256 for both. No execution authorization is granted.
If an output already exists, stop and inspect it; do not delete or replace it.

## 5. What we do next

Review the eight original HumanEval specifications, existing oracle domains,
and independent correctness assumptions. Then write a separate reviewed
**development-only** fault-search protocol, and only then run additional
sandboxed candidate tests. Compare naturally incorrect LLM candidates and
controlled mutants as separate populations. The current eight-task cohort is
an engineering pilot, not a sufficient publication-grade evaluation.

The original V3, V4 attestation, frozen Phase 2F data, source candidates, saved
reports, and snapshots are never modified by this starter.

# Phase 2H-E3C: Frozen MBPP+ EvalPlus sample staging (v1)

## Scope and research rationale

Phase 2H-E3B v1.1 is now frozen and verified: 20 MBPP+ selected tasks, 1,598 JSON-exported plus-input arguments across 17 tasks; the other three selected task IDs are `Mbpp/106`, `Mbpp/409`, and `Mbpp/720`. Three missing exported input sets are **not** test passes. The E2/E3A cohort includes 39 MBPP+ statically eligible candidate sources (from 40 responses), 40 LiveCodeBench syntactically eligible sources, and 13 BigCodeBench-Hard eligible sources. Official execution adapters remain blocked.

This package creates a **development-only, unchanged-source sample JSONL for the official EvalPlus MBPP+ evaluator**, with a separate candidate provenance and duplicate-AST mapping. Nothing in this package executes code, downloads datasets, calls Gemini, runs Docker, computes reference outputs, or authorizes program testing. The exported file follows the `task_id` / `solution` shape described in the EvalPlus documentation. **Compatibility of the 39 selected sample rows with an actual pinned EvalPlus v0.2.0 evaluator has not been demonstrated.** In particular, multi-sample-per-task handling, task filtering, sanitizer/prompt conventions, special oracles, and the actual dataset version must be canary-checked before any Docker evaluation.

Crucially, the frozen E3B JSON export having zero cases for three tasks does not prove that the original official benchmark contains zero tests. Never manufacture expected outputs or count such tasks as passing. In the future, a validated official EvalPlus evaluator may read its pinned original dataset and handle supported non-JSON input objects, but that behavior must be verified and documented independently.

## Frozen predecessor checks

- E2 results: `d6107ab8c5771df03986a4de4c8c96534dac7d84fff19274eaabe677a4f9ff3d`
- E3A snapshot: `939ea2dadcd8055d51c440466a5fc359648b481935bdf46a4f5098c4deff0faf`
- E3B v1.1 snapshot: `1a00a5075ce6be224a54450bacf2c93fcad1c2d1876b0e762211db3ed04e1154`
- E3C will not modify these, nor will it rerun any Gemini requests or candidate programs.

## Installation and execution (Mac)

Download `phase2h_e3c_mbpp_evalplus_export_v1.zip` to `~/Downloads`.

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3c_mbpp_evalplus_export_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3C_MBPP_EVALPLUS_EXPORT_V1.txt
.venv/bin/python -m unittest -q test_phase2h_e3c_mbpp_evalplus_export_v1
.venv/bin/python phase2h_e3c_mbpp_evalplus_export_v1.py --preflight
```

Only if `--preflight` passes all frozen checks:

```bash
.venv/bin/python phase2h_e3c_mbpp_evalplus_export_v1.py --setup-all
.venv/bin/python phase2h_e3c_mbpp_evalplus_export_v1.py --review
```

This creates **write-once** artifacts under `results/phase2h/e3c_mbpp_evalplus_export_v1/`:

1. `mbpp_evalplus_samples_v1.jsonl`: 39 rows, original extracted source untouched; `task_id`, `solution`. This is **not yet an approved executable suite**.
2. `mbpp_sample_provenance_v1.json`: one row per sample, joining its source hash, original Gemini attempt ID, task ID, zero-export-case flag, and same-task AST duplicates.
3. `plan_v1.json`: exact hashes of these two artifacts and frozen upstream snapshot pins; marks all execution as blocked.

A separate snapshot is written at `~/ResearchEvidence/phase2h_e3c_mbpp_evalplus_export_v1/`, and `PHASE 2H-E3C SAMPLE EXPORT SNAPSHOT: VERIFIED` is printed. Preserve the resulting SHA-256. If the program errors after a partial write, do not delete or rerun work blindly. Inspect the existing records first.

## Further research steps (not included or authorized)

1. Identify and hash-pin the **actual MBPP+ v0.2.0 original test corpus and EvalPlus evaluator source**; investigate `Mbpp/106`, `Mbpp/409`, `Mbpp/720` against their real original definitions and test serialization.
2. Validate evaluator data version and comparator behavior by running **ground truth and deliberately incorrect canaries in a separately approved restricted, pinned Docker image**. Confirm all nonempty tasks have tests and that repeated candidate task IDs are supported as intended.
3. Only with a new execution budget and explicit user authorization, run and audit development-only generated code within a network-disabled, resource-limited container. Preserve all errors, timeouts and candidate-to-result mapping. Syntax errors and zero-test tasks are not semantic passes.
4. Pin separate **public-development** tests and official I/O contract for selected LiveCodeBench tasks, and pinned official instruct/hard tests with dependency image for BigCodeBench-Hard. Never score private/hidden or reserved tasks in development.
5. Measure semantic fault yield **per benchmark**, de-duplicate for analysis as appropriate, and independently replay observed witnesses before adaptive-controller experiments.

The official EvalPlus documentation describes the JSONL `task_id`/`solution` schema and `--dataset mbpp` evaluation: https://github.com/evalplus/evalplus . It does not justify executing this export before environment and oracle review.

## Packaging validation

12 focused offline tests pass in a synthetic environment, including a complete write-once snapshot and tamper detection. All test candidates are synthetic inert strings; no source is evaluated or imported. The code has not been executed against the user's Mac datasets in this packaging environment; `--preflight` is required.

# Phase 2H-E3B v1.1: Empty MBPP+ exported case bridge correction

## Why v1 rejected the real data

The original Phase 2H-D validated source adapter permits MBPP+ rows to contain an empty `plus_inputs` list. Its original export converts only JSON-safe positional arguments; unsupported nested Python values are excluded. The frozen dataset may therefore contain zero JSON-exportable inputs for a selected task, even if the underlying official release has other tests. The v1 E3B bridge rejected every empty list with `ValueError: MBPP+ plus inputs unavailable or out of scope`. Offline v1 unit fixtures contained at least two inputs per task, so they did not catch the issue. The original user's failed `--preflight` did not create or modify E3B evidence.

This v1.1 change **does not** modify source exports, selected task IDs, prompts, Gemini responses, or E2/E3A snapshots. It allows an empty *verified source export* list to be represented as `ZERO_CASES_IN_VERIFIED_EXPORT` and explicitly not evaluable by the bridge. It retains all twenty selected MBPP+ task identities and 92 statically eligible generated candidates. Missing and malformed test input objects remain errors. A zero-case task is neither a correctness pass nor a semantic mismatch; its actual official test availability is unresolved until source and oracle review.

## Frozen upstream pins (read-only)

- E3A plan SHA-256: `f62e22468bc4dc100839fe4eb91dde39cb2d1707cc30aacfcf583132abd48758`
- E3A results snapshot SHA-256: `939ea2dadcd8055d51c440466a5fc359648b481935bdf46a4f5098c4deff0faf`
- E2 acquisition snapshot SHA-256: `d6107ab8c5771df03986a4de4c8c96534dac7d84fff19274eaabe677a4f9ff3d`
- Phase 2H-D design plan SHA-256: `e79192f868b97e9df9c0578df1ed7a8b105de9c150e94e8959d5ff4713655cc0`

The new runner uses a separate results directory `results/phase2h/e3b_offline_bridge_v1_1` and separate snapshot location `~/ResearchEvidence/phase2h_e3b_offline_bridge_v1_1`. It cannot overwrite v1 or any frozen predecessor data through normal operations.

## Mac instructions

Place `phase2h_e3b_zero_case_fix_v1_1.zip` in `~/Downloads` and run:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3b_zero_case_fix_v1_1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3B_ZERO_CASE_FIX_V1_1.txt
.venv/bin/python -m unittest -q test_phase2h_e3b_offline_bridge_v1_1 test_phase2h_e3b_offline_integration_v1_1
.venv/bin/python phase2h_e3b_offline_bridge_v1_1.py --preflight
```

`--preflight` is read-only and does not execute candidate code, official oracles, model APIs, Docker, or network requests. It prints actual zero-input MBPP+ task IDs from the user's frozen export. STOP if it fails any integrity/source/task/candidate-count checks. Do not change the upstream exports to force success.

If it passes, run once:

```bash
.venv/bin/python phase2h_e3b_offline_bridge_v1_1.py --setup-all
.venv/bin/python phase2h_e3b_offline_bridge_v1_1.py --review
```

`--setup-all` creates a new write-once bridge and verified snapshot. If it is interrupted after creating output files, STOP and inspect; do not delete, regenerate, or repeat it blindly. Save the printed **new** E3B v1.1 snapshot manifest SHA-256.

## Generated evidence

1. `mbpp_selected_plus_input_bridge_v1_1.json`: 20 selected MBPP+ task identities, preserved JSON positional test inputs (including empty lists), explicit zero-case task IDs, zero expected output labels, special-oracle flags, and `verified_for_execution: false` for each task.
2. `benchmark_test_contract_crosswalk_v1_1.json`: 50 tasks, 92 statically eligible candidate mappings, input availability and prior evidence fingerprints. All official test and execution authorization flags remain false.
3. `official_oracle_readiness_v1_1.json`: count and exact IDs of MBPP+ selected tasks with zero exported inputs; blockers per benchmark; `semantic_fault_yield: null`, zero semantic candidate executions.
4. `plan_v1.json`: deterministic SHA-256s of the three output files and frozen predecessor hash lineage.
5. Snapshot at `~/ResearchEvidence/phase2h_e3b_offline_bridge_v1_1`: one runner plus four artifacts and the snapshot manifest.

## Required follow-up, not automated here

Do not use an empty MBPP+ plus-input list as a passing result, and do not silently substitute tests from another release. Check the official EvalPlus v0.2.0 task inputs and case serialization for the reported zero-case IDs; if any task genuinely requires non-JSON positional objects, design a separately frozen, reviewed serialization/adapter under a new version. Pin official output-oracle special cases and their provenance before any sandboxed candidate execution. LiveCodeBench and BigCodeBench-Hard remain blocked on official, versioned tests/dependencies/evaluation protocols. Independent authorization is required before executing generated source.

## Local verification results

This package was exercised offline using mock source and ledger fixtures: original v1 tests 17/17 passed and v1.1 tests 21/21 passed, including an end-to-end temporary write-once snapshot with two zero-input MBPP+ tasks and tamper detection. The v1.1 code has **not** been run against the user's actual Mac export in this packaging environment; `--preflight` provides that check.

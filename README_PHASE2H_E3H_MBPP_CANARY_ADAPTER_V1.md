# Phase 2H-E3H v1 — Complete selected-task EvalPlus adapter (offline stage)

**Research project:** Learning to Find Failures: Adaptive Counterexample Search for LLM-Generated Programs.

**This release contains full source code**, a dependency-injected selected-task EvalPlus adapter, a frozen canary-selection planner, regression tests, and integrity checksums. It is the code implementation of the E3H **offline selected-task adapter and canary plan**, NOT permission to run any official canonical/reference code, EvalPlus evaluation, or Gemini programs.

## What this version actually does

- Reads the **already frozen E3E** 20-task/39-candidate manifest and selected official MBPP+ task source hashes.
- Verifies **the actual E3G v1.1 successful Docker smoke snapshot**, not simulated test output, and does **not replay E3G Docker canaries**.
- Rechecks the pinned official compressed MBPP+ v0.2.0 dataset with SHA-256 `af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63`.
- Revalidates all 20 selected task IDs, prompts, entry points, canonical hashes, 61 base inputs, and 2,119 plus inputs against the E3E frozen manifest.
- Reads the *installed* EvalPlus 0.3.1 Python source as text (no imports) and statically checks its `check_correctness` signature, use of `untrusted_check`, full-dataset coverage guard, and shared pickle ground-truth cache.
- Creates a deterministic plan with **five trusted canary tasks**, each requiring one positive reference and one deliberately wrong reference, for **10 planned canaries**. This plan is source-hash-only; canonical and model source are **not copied** into new public-facing manifests.
- Supplies pure Python adapter functions for exact-task checks, an in-memory trusted-reference computation callback, `check_correctness` dispatch callback, and strict PASS/FAIL canary-result interpretation. These functions use **dependency injection** so unit tests do not import or execute EvalPlus.
- Creates write-once local evidence and a separate verified snapshot under `~/ResearchEvidence`. The old E2, E3A–E3G snapshots remain untouched.

## Important limits

**No `--run` option exists in this CLI.** `--preflight`, `--setup-all`, and `--review` DO NOT call Docker, EvalPlus, Gemini, untrusted-generated programs, or canonical/official reference code.

Do **not** import the adapter and invoke the real official `trusted_exec` or `check_correctness` callbacks on your Mac. Those callbacks execute program source. They require a separately verified and approved restricted Linux container and dependency lock.

The pinned `python:3.11-slim` Docker image used by E3G was verified for smoke tests, but it has **not** been demonstrated to include EvalPlus 0.3.1, NumPy, or all evaluation dependencies. Accordingly, this package does not misrepresent runtime readiness.

Official EvalPlus `get_groundtruth` uses a hash-derived **pickle cache** and the default CLI asserts full benchmark task coverage. Our selected 20-task experiment must **not** call the full CLI with 20 tasks, and must **not** write subset-only reference outputs into that full-dataset pickle cache. The adapter's future in-container path uses injected `trusted_exec` in memory and `check_correctness` per selected task, avoiding those cache accesses. The actual dynamic comparator, deserialization, error cases and special-oracle behavior remain **unverified** until separately authorized canary execution.

Positive official canaries compared to their own outputs establish evaluator compatibility, **not independent semantic truth**. Include wrong negative canaries and separately review task-specific oracles.

## Files

- `phase2h_e3h_mbpp_canary_adapter_v1.py`: offline CLI, frozen evidence verification, source AST audit, task/candidate integrity and selected-canary planner, and snapshot.
- `phase2h_e3h_selected_evalplus_adapter_v1.py`: full dependency-injected selected-task adapter, for a *later approved sandbox use*.
- `test_phase2h_e3h_mbpp_canary_adapter_v1.py`: offline unit tests, including fake-callback dispatch, cache-plan guardrails, negative controls, snapshot write-once, tamper checks and historical smoke checks.
- `SHA256SUMS_PHASE2H_E3H_MBPP_CANARY_ADAPTER_V1.txt`: release SHA-256 checksums for these three files and this README, plus a hash check of predecessor source files on your Mac.

## Mac installation — no code execution in this stage

Download this ZIP into `~/Downloads`. From your existing project:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3h_mbpp_canary_adapter_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3H_MBPP_CANARY_ADAPTER_V1.txt
.venv/bin/python -m unittest -q test_phase2h_e3h_mbpp_canary_adapter_v1
```

Expected: unit tests pass; messages printed by tests refer to **simulated fixtures**, not to actual E3H snapshots or canary results.

Then verify **your real project** and the exact official compressed dataset:

```bash
DATASET="$HOME/ResearchEvidence/official_datasets/mbppplus/v0.2.0/MbppPlus.jsonl.gz"
HASH=af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63

.venv/bin/python phase2h_e3h_mbpp_canary_adapter_v1.py \
  --preflight --dataset-file "$DATASET" --expected-dataset-sha256 "$HASH"
```

**Only if the real preflight passes**, create the one-time frozen E3H evidence:

```bash
.venv/bin/python phase2h_e3h_mbpp_canary_adapter_v1.py \
  --setup-all --dataset-file "$DATASET" --expected-dataset-sha256 "$HASH"

.venv/bin/python phase2h_e3h_mbpp_canary_adapter_v1.py \
  --review --dataset-file "$DATASET" --expected-dataset-sha256 "$HASH"
```

Expected: `PHASE 2H-E3H OFFLINE ADAPTER SNAPSHOT: VERIFIED; EXECUTION BLOCKED` and a fresh E3H snapshot manifest hash.

Location: `/Users/jo/ResearchEvidence/phase2h_e3h_mbpp_canary_adapter_v1`.

**If any check fails:** stop; never delete/overwrite completed evidence, pull images silently, or rerun ambiguous execution.

## After E3H

1. Verify an offline, container-compatible dependency lock for official EvalPlus 0.3.1, the exact image identity, and official native input decoding.
2. Produce and inspect a dedicated reference-canary execution package that runs the 10 canaries in an isolated, read-only, non-root, network-disabled resource-limited container. Write a **new owner authorization** bound to that exact runner, image and case list. The historical four-case E3G authorization **cannot** authorize E3H.
3. Run the canaries with write-once reservation/outcome files and no automatic replay. Require positive `PASS` base+plus and negative `FAIL` base+plus; treat TIMEOUT/ERROR/UNKNOWN as review failures.
4. Only after an independently authorized EvalPlus reference-canary pass can the 39 previously staged Gemini programs be eligible for a **separate** candidate-execution request.

**Interpretation:** this package implements the selected-task adapter, plan and research evidence. It makes no claims about natural semantic-fault yield.

# Phase 2H-E2: one unified multi-benchmark research workflow (v1)

## Purpose and truthful scope

This package prepares acquisition across all **three NEW dataset families** selected in the already frozen Phase 2H-D v1.1 design: **MBPP+ (20 tasks), LiveCodeBench (20 tasks), BigCodeBench-Hard (10 tasks)**. HumanEval+ and custom-input studies have already been completed and frozen in Phase 2H-E1; this package DOES NOT re-execute them.

- **E2-A: fully implemented.** Verify the frozen Phase 2H-D and E1 evidence, derive exactly 50 development-only prompts, check source provenance, record task-difficulty/dependency metadata, freeze a separate, write-once design.
- **E2-B: fully implemented, subject to YOUR explicit interactive approval.** Up to **100 sequential Gemini requests** through the Google Gemini Developer API, `gemini-3.8-flash`, two per selected task (temperature 0.8 and 1.0), at most 8,192 output tokens/request. Save reservation, raw response, extracted source and audit evidence for each attempt. Do not retry ambiguous requests. Preserve HTTP failures, missing output, invalid syntax and same-task duplicates. No user source code is executed.
- **E2-C: static verification and semantic-verification readiness implemented.** Parse source as Python 3.11, check entry point for MBPP+/BigCodeBench, list imports, hash normalized AST, and explain benchmark-specific missing verification prerequisites. **Actual semantic verification not implemented or authorized.**
- **E2-D: status and evidence reporting implemented.** This cannot truthfully produce a numerical natural-fault yield until E2-C has independently reviewed task contracts, official expected results and separately authorized guarded execution. **`NOT MEASURED` is distinct from zero faults.**

The user requested an all-at-once workflow. We provide **one package for all stages**, with a **one-command offline preparation** and a **one-command sequential, explicitly approved Gemini acquisition**. We do NOT provide an unsafe one-command bypass for semantic verification: these three benchmarks require different test oracles/execution environments. This limitation is substantive, not merely a CLI design choice.

## Grounded predecessors (DO NOT rerun, modify or delete)

- Phase 2H-D v1.1 design plan SHA-256: `e79192f868b97e9df9c0578df1ed7a8b105de9c150e94e8959d5ff4713655cc0`.
- Phase 2H-D v1.1 snapshot manifest SHA-256: `ebba95133a2d5fa8b63cd16b54017533891402db499e0a61b241b11c529b6e85`.
- Phase 2H-E1 verified results snapshot SHA-256: `7f8df921a0e129bb8f6ede90e085089997ab097c98bf7385e0a7b221ce22fb46` (16/16; 2,540 guarded calls; 0 observed semantic mismatches).
- The original 16 Gemini candidates, 2,048 Phase 2H-C calls, 1,270 E1 labels and all prior authorization/evidence remain frozen and unchanged.

This package does not install or depend on `evalplus`, Hugging Face datasets, or BigCodeBench at runtime for acquisition; it reads the already pinned and verified local task-selection exports and frozen design. Only `python-dotenv` is optional if Gemini credentials are in `.env` rather than in the process environment. Network is used ONLY by `--acquire-next` / `--acquire-all`.

## Installation: from VS Code on your Mac

Download ZIP `phase2h_e2_unified_v1.zip` into `~/Downloads`. Then:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e2_unified_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E2_UNIFIED_V1.txt
.venv/bin/python -m unittest -v test_phase2h_e2_unified_v1
```

**Expected: 44 new offline tests pass.** The author also ran 128 tests combined across 2H-D, E1, E2 in a clean integration folder. None of those tests made Gemini API calls or ran model-generated Python.

### E2-A — offline preparation in one command

```bash
.venv/bin/python phase2h_e2_unified_v1.py --preflight
.venv/bin/python phase2h_e2_unified_v1.py --dry-run
.venv/bin/python phase2h_e2_unified_v1.py --setup-all
```

`--setup-all` runs prepare, plan verification, per-dataset review, and write-once design snapshot. All fifty prompt files are created under:

`results/phase2h/e2_unified_v1/prompts/task_001.txt` ... `task_050.txt`

The snapshot is written to:

`~/ResearchEvidence/phase2h_e2_unified_design_v1`

Look for `PHASE 2H-E2 DESIGN SNAPSHOT: VERIFIED`. Keep the plan hash and snapshot manifest hash. **Do not repeat `--setup-all`**, which refuses overwrite.

After the snapshot, inspect generated prompt files and the **reviewed** LiveCodeBench difficulty distribution, contest dates and BigCodeBench library metadata. Our previously frozen D design was SHA-ranked within a capped export; it is not assured to contain only hard tasks. It is development-only and may be biased by the exporter selecting the first 48/32 records.

### E2-B — explicit separate Google API approval (potential charges)

**Stop for source/task review and billing approval before continuing.** The code never silently authorizes itself. To approve the pinned 100-request plan, run:

```bash
.venv/bin/python phase2h_e2_unified_v1.py --authorize-acquisition
```

The program asks on the controlling terminal for this exact text:

`AUTHORIZE PHASE 2H-E2 100 GEMINI ACQUISITIONS`

This writes an authorization record, but makes no model call. The script does **not** enforce a dollar-spend ceiling. The actual cost depends on the Google API account/tier and current pricing; verify your spending controls before approval. The model revision and outputs are not fully reproducible (a local replicate/slot label is **not** transmitted as a Google random seed).

Use the same Google API key already used in the earlier Gemini pilot. Do not upload or print it. The tool checks `GOOGLE_API_KEY` / `GEMINI_API_KEY` process variables and optionally the existing `.env` using `python-dotenv`; it rejects conflicting keys.

If `.env` is used and `python-dotenv` is missing:

```bash
.venv/bin/python -m pip install python-dotenv
```

Screen the **first request only**, then audit:

```bash
.venv/bin/python phase2h_e2_unified_v1.py --acquire-next
.venv/bin/python phase2h_e2_unified_v1.py --audit
.venv/bin/python phase2h_e2_unified_v1.py --report
```

Only if the first response is settled correctly, invoke the single sequential run for the remaining attempts:

```bash
.venv/bin/python phase2h_e2_unified_v1.py --acquire-all
.venv/bin/python phase2h_e2_unified_v1.py --audit
.venv/bin/python phase2h_e2_unified_v1.py --report
```

The runner **does not replay** the first attempt and never automatically retries a request. If the provider responds with HTTP 429, no output, an unexpected error, or an interrupted reservation, the automatic loop stops. **Do not delete an attempt folder, repeat the request or reset the ledger.** Read the audit and discuss the recorded status.

When 100 slots are settled (whether success or recorded API errors), and only then:

```bash
.venv/bin/python phase2h_e2_unified_v1.py --finalize-acquisition
```

This verifies all 100 attempts, reports counts, and creates the write-once acquisition snapshot at:

`~/ResearchEvidence/phase2h_e2_unified_acquisition_v1`

A recorded HTTP error is still an attempted slot, not a received program. Syntax errors are *generation-quality observations*, **not semantic counterexamples or proven faults**. Same-task AST duplicates are retained as evidence.

### E2-C / E2-D — readiness and honest reports; no execution gate bypass

```bash
.venv/bin/python phase2h_e2_unified_v1.py --verification-readiness
```

This command is read-only. Its `semantic_fault_yield` remains `null`/NOT MEASURED, and `semantic_verifier_ready` is false for all three datasets until new, separately pinned evidence exists:

1. **MBPP+:** authoritative function semantics, official test inputs and expected-output strategy, including EvalPlus special-oracle handling; execute reference implementations only in a separately approved, pinned and restricted Docker environment. `plus_inputs` alone are not expected outputs.
2. **LiveCodeBench:** pinned official test I/O, explicit per-task classification of stdin/stdout versus callable interface, normalizers and resource budgets; dedicated sandbox runner.
3. **BigCodeBench-Hard:** exact per-task test cases, dependency lock, compatible pinned Docker image, network restrictions and explicit safety review. The existing `python:3.11-slim` image is not automatically sufficient.

Only after we prepare those separate benchmark-native verifier adapters and authorize their testing budget can we responsibly compute per-dataset natural fault yields. We must never run untrusted model-produced code in the Mac host Python process or import it simply to check correctness. Do not expose discovery cases to future scored adaptive-search agents. Keep reserved tasks unused.

### Research caveats

All tasks used here are public benchmarks and may overlap training data. Both phase-2F and phase-2H prior prompts have public examples. The D selections are drawn from capped exports; they are not representative full-benchmark samples. The user has not completed an independent human oracle review. Neither a syntax-valid program nor a collection of tests with no observed faults guarantees correctness. The archival snapshots are local hash-verified copies, not off-device immutable backups. No Phase 2I learned-controller scoring is authorized by this package.

### Commands index

- `--preflight`, `--dry-run`, `--setup-all` (offline A)
- `--verify`, `--review`, `--snapshot-design` (offline A, optional read-only except snapshot)
- `--authorize-acquisition` (interactive authorization, B)
- `--acquire-next`, `--acquire-all` (network Gemini requests, B)
- `--audit`, `--report`, `--finalize-acquisition`, `--snapshot-acquisition` (B audit/freeze)
- `--verification-readiness` (C/D blockers, no model or candidate execution)

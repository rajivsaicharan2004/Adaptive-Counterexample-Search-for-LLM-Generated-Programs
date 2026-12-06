# Phase 2H-E1 v1 — HumanEval+ and Custom Fault-Yield Investigation

**Status: offline-tested software package, NOT an executed research experiment.**

This is a versioned, stand-alone guarded screening runner for the user's existing 16 Gemini-generated HumanEval solutions. It does not change any Phase 2F/2G/2H-A/B/C/D artifacts, does not call any model provider, and does not authorize scored search. The user's frozen Phase 2H-C remains 16 programs screened with no detected errors across 2,048 checks. New E1 screens must be reported separately and as exploratory development-only evidence.

## What this package includes

- `phase2h_e1_fault_yield_v1.py` — source-hash-pinned input verification, write-once design, dual-oracle labeling, isolated Docker screen, audit, source/family-stratified report, snapshots.
- `test_phase2h_e1_fault_yield_v1.py` — offline tests with mocked Docker responses, including semantic replay, timeout, aborted batch, source hashes, no retry on ambiguous reservation, tamper checks.
- `README_PHASE2H_E1_FAULT_YIELD_V1.md` — protocol and operating procedure.
- `SHA256SUMS_PHASE2H_E1_FAULT_YIELD_V1.txt` — hashes of all package files and pinned predecessor source files that must be present at original locations in user's local project.

The package does not include prior generated model code, external datasets, or frozen evidence. They **must already exist unchanged** in `/Users/jo/projects/Research` and `~/ResearchEvidence`.

## Source evidence pins

- D v1.1 plan: `e79192f868b97e9df9c0578df1ed7a8b105de9c150e94e8959d5ff4713655cc0`.
- D v1.1 sequestered inputs: `1b9d8bac21aded71709c352c497c93a88c927af93761830bf1e1d2f07ad58eb4`.
- D v1.1 snapshot: `ebba95133a2d5fa8b63cd16b54017533891402db499e0a61b241b11c529b6e85`.
- C prior results snapshot: `c3a95541534782ea8037cb203d8e51772d2de346b8c8d0aef85c2c4115809ad0`, independently checked by the frozen D preflight.
- Reuses existing Docker validator source SHA: `3caa9b9ac001b6dbf27a965def79ecf9ccaddf56496d16ff0bcf736e253bd13c` with its pinned digest image, network off, read-only FS, resource limits.

## Inputs and arithmetic

- 886 compatible HumanEval+ cases, from v1.1 frozen selection, not from all 164 tasks and not all available raw EvalPlus tests.
- 320 custom base cases over the eight frozen tasks (40 per task); 64 additional `derived_args` for proposed metamorphic relations (8 per task).
- Input manifest totals 1,270 distinct cases across tasks, with no exact overlap within task. Existing D phase excludes exact Phase 2H-C cases and HumanEval+ duplicates by its own rules; E1 revalidates uniqueness and the trusted domain contracts.
- Each task has two original Gemini candidates, so 2,540 screening case calls. One possible replay per candidate = max 16 more calls. Total ceiling **2,556 guarded case calls**.
- Input generation/selection is development-biased, not a random sample, and not held-out.
- All 64 proposed metamorphic relations are checked against two oracles at *label* time; disagreement with a proposed relation does not automatically label a Gemini program faulty. Two oracle implementations agreeing is not the same as independent external validation.
- A candidate failing with a runtime error or timeout is not automatically a confirmed semantic mismatch. Semantic mismatch status requires a second Docker reproduction. Classification and per-source/per-family counts are preserved.

## Step 1 — Install, verify, offline test

Download the ZIP and save it to Downloads. Do **not** overwrite existing files from older phases.

```bash
cd /Users/jo/projects/Research
ls -lh ~/Downloads/phase2h_e1_fault_yield_v1.zip
unzip -n ~/Downloads/phase2h_e1_fault_yield_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E1_FAULT_YIELD_V1.txt
.venv/bin/python -m unittest -v test_phase2h_e1_fault_yield_v1
```

If the checksum check fails, do not execute the script. Confirm the original predecessor paths are present and not modified.

## Step 2 — Read-only preflight and write-once design

```bash
.venv/bin/python phase2h_e1_fault_yield_v1.py --preflight
.venv/bin/python phase2h_e1_fault_yield_v1.py --prepare
.venv/bin/python phase2h_e1_fault_yield_v1.py --verify
.venv/bin/python phase2h_e1_fault_yield_v1.py --dry-run
.venv/bin/python phase2h_e1_fault_yield_v1.py --snapshot-design
```

New write-once work directory: `results/phase2h/e1_fault_yield_v1/`.
New design snapshot: `~/ResearchEvidence/phase2h_e1_fault_yield_design_v1/`.

**STOP at `PHASE 2H-E1 DESIGN SNAPSHOT: VERIFIED`.** Review plan SHA-256, input SHA-256, and design snapshot SHA-256 before any execution. No oracle outputs, model requests or candidate/Docker execution are produced in Steps 1–2. The previous research remains unchanged.

## Step 3 — Separate authorization (only after explicit researcher approval)

```bash
.venv/bin/python phase2h_e1_fault_yield_v1.py --authorize
```

The program requires an interactive controlling terminal and exact phrase:

```
AUTHORIZE PHASE 2H-E1 2556 GUARDED CASE CALLS
```

This authorizes **trusted dual-oracle labeling and at most 2,556 candidate case calls** only for the 16 frozen Gemini programs. It does not call Gemini, conduct held-out tests, or authorize later scored adaptive search. The authorization binds the immutable runner source and design snapshot. Reauthorization or overwrite is rejected.

## Step 4 — Labels, single pilot, audit

```bash
.venv/bin/python phase2h_e1_fault_yield_v1.py --label
.venv/bin/python phase2h_e1_fault_yield_v1.py --run-next
.venv/bin/python phase2h_e1_fault_yield_v1.py --audit
.venv/bin/python phase2h_e1_fault_yield_v1.py --report
```

The label operation uses only the pinned trusted oracle functions on valid input data; it writes the first labels file once. The first `--run-next` invokes the original restricted Docker worker for `PH2HG-001`, never imports or runs Gemini code on the Mac host. **Stop after the first report for review.**

If Docker is unavailable or its pinned image is missing, `--run-next` checks that before reserving the attempt. If a reservation exists without a final report, **do not rerun**: it is considered ambiguous. If a completed report shows infrastructure error, do not erase or rerun it. Preserve evidence for the research record.

## Step 5 — Remaining 15, after reviewing the pilot

```bash
.venv/bin/python phase2h_e1_fault_yield_v1.py --run-all
.venv/bin/python phase2h_e1_fault_yield_v1.py --audit
.venv/bin/python phase2h_e1_fault_yield_v1.py --report
```

This runs remaining candidates sequentially, eight cases per isolated Docker worker invocation; no parallel execution or automatic retry. The command stops on ambiguous infrastructure errors or inconclusive mismatch replay. Every recorded slot counts toward the denominator.

Only after 16 reports and a passing audit:

```bash
.venv/bin/python phase2h_e1_fault_yield_v1.py --snapshot-results
```

Result snapshot: `~/ResearchEvidence/phase2h_e1_fault_yield_results_v1/`.

## Limitations for the paper

- Existing model outputs may have been influenced by public HumanEval+ tests during training; this is **not blind generalization**.
- Development inputs selected for discovering faults must not appear in the adaptive controller's test-time search budget, tuning data for subsequent scored claims, or independent held-out evaluation.
- The 886 HumanEval+ tests represent a **frozen compatible subset**, not all EvalPlus test cases; the selection excludes off-contract or duplicate inputs.
- Custom relation claims are checked by oracles at labeling, but agreement is self-reviewed rather than independent validation.
- 16 existing programs and eight small tasks cannot support broad fault-yield claims or substitute for the proposed new-task cohort.
- This package does not implement MBPP+, LiveCodeBench or BigCodeBench program generation and guarded evaluation. Those require new versioned protocols and permissions.
- The code was tested with offline mocks, not with live candidate/Docker execution in the delivery container. Real-world platform compatibility must be verified using the explicit Mac preflight and first-run audit.

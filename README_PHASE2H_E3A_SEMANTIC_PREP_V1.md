# Phase 2H-E3A — Frozen Gemini Cohort & Semantic-Verification Preparation v1

## Scope and current evidence

This package advances **development-only** research on *Learning to Find Failures: Adaptive Counterexample Search for LLM-Generated Programs*. It checks the precise E2 recovered acquisition snapshot, performs independent integrity/ledger audit using the *existing original* recovery code, and prepares a write-once candidate index, source-bearing JSONL file, and per-benchmark verification-readiness contract. **It does not execute model-generated source, run oracles, contact Google Gemini, contact the network, run Docker, use private/heldout test data, or claim a measured fault yield.**

Expected original frozen results (from the Mac terminal log, not synthetic tests): E2 plan SHA-256 `846df602b9bdb119daf1583a067ef300b7d8d97fb8843f52c686d368ac8d22e5`; E2 acquisition authorization SHA-256 `c298f918dc8a0eaeb1aed44f1d11485135adc661637e4d15433c2737d9be1d3a`; E2 recovered acquisition snapshot SHA-256 `d6107ab8c5771df03986a4de4c8c96534dac7d84fff19274eaabe677a4f9ff3d`. The snapshot is expected at `/Users/jo/ResearchEvidence/phase2h_e2_recovered_acquisition_v1_2` (computed via `Path.home()`, not hard-coded). Two indeterminate Gemini responses `PH2HE2-084` and `PH2HE2-096` remain unknown, never regenerated. Total: 100 settled slots; 98 RECEIVED; 40 LiveCodeBench syntax-only; 52 MBPP+/BigCodeBench-Hard syntax-and-entry intake; 6 invalid syntax/encoding; zero semantic evaluations.

## Installation on the Mac

Download `phase2h_e3a_semantic_prep_v1.zip` into `~/Downloads`, then:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3a_semantic_prep_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3A_SEMANTIC_PREP_V1.txt
.venv/bin/python -m unittest -q test_phase2h_e3_semantic_prep_v1
.venv/bin/python phase2h_e3_semantic_prep_v1.py --preflight
```

The tests are strictly mocked and **do not run a generated candidate**. `--preflight` requires a valid real E2 snapshot and 100-slot ledger, but does no writes. If any command reports a mismatch, stop. Do not modify frozen files or scripts to force the hash to match.

After preflight succeeds, perform the complete **offline** design freeze:

```bash
.venv/bin/python phase2h_e3_semantic_prep_v1.py --setup-all
```

This performs `--preflight`, `--prepare`, `--verify`/`--review`, and `--snapshot-design` once. It creates a *new* write-once workspace `results/phase2h/e3_semantic_prep_v1` and an evidence snapshot at `~/ResearchEvidence/phase2h_e3_semantic_prep_v1`. **Never repeat `--setup-all` after successful completion**: write-once mode intentionally prevents overwriting. Afterwards use the read-only commands:

```bash
.venv/bin/python phase2h_e3_semantic_prep_v1.py --verify
.venv/bin/python phase2h_e3_semantic_prep_v1.py --review
```

Do not run `--prepare` or `--snapshot-design` again after their first success. If setup is interrupted, inspect existing files and preserve the partial evidence; no automatic reset/retry.

## Artifacts, interpretation, and limitations

- `plan_v1.json`: versioned E2 lineage, hashes of new files, and explicit **no-execution** policy.
- `candidate_inventory_v1.json`: one record for all 100 attempts; timeout evidence and syntax errors remain visible; per-task same-AST and byte-identical repeats are *annotated, not silently deduplicated*.
- `candidate_staging_v1.jsonl`: exactly 92 JSON objects storing verified original generated code as **string data**. Not runnable scripts; these are *eligible for subsequent protocol review*, not certified correct/executable.
- `readiness_report_v1.json`: per-benchmark 40 MBPP+, 40 LiveCodeBench, and 20 BigCodeBench-Hard acquisition slots; the blocked protocol requirements below. `confirmed_semantic_faults` and `scored_faults` are **null/unknown**, not zero.

### Required future protocols — **not implemented or authorized here**

**MBPP+**: frozen public development input list alone lacks canonical expected outputs and special-oracle behavior. Use a pinned EvalPlus release (`v0.2.0` from Phase 2H-D) and its official handling for `MBPP_OUTPUT_SET_EQ_TASKS`, output-non-None cases, numerical tolerance and other special cases. Compute reference expected outputs separately in a guarded/trusted step, record the output checksums and prove task selection matches the 20 frozen *development* IDs. The standard EvalPlus CLI may assume a full benchmark; don't invoke it on this subset without an audited subset adapter. Only after review and separate owner authorization may model-generated programs run in isolated Docker.

**LiveCodeBench**: the existing frozen export intentionally omitted original test/runner/hidden fields. 20/20 selected tasks are labelled hard, but this is a limited, biased public subset. Pin the official runner and the exact public development I/O cases, check each task's callable vs `stdin/stdout` contract, and prevent contamination or access to reserved/hidden tasks. Preserve the official runner's output-comparison rules and the distinction between algorithmic mismatch and infrastructure failure. Syntax-only does *not* verify the I/O contract.

**BigCodeBench-Hard**: original export kept instructions, entry point, library metadata, **not** tests, canonical outputs, or installable dependency pins. Pin official `instruct`-split test harness, dependency lock/image digest, restrict CPU/RAM/time/OS capabilities and network, run official ground-truth checks before candidates. The 6 syntax-invalid responses should be reported as **generation/static errors**, not retroactively counted as observed semantic mismatches. Two timeout slots have no candidate source and are *missing observations*, not failures.

**Docker threat model**: network-disabled containers with image digest pins, read-only filesystem, non-root user, `--cap-drop=ALL`, `no-new-privileges`, PID/CPU/memory limits, isolated scratch space, and detached inputs are necessary mitigations, but Docker alone is not a formal security guarantee. No new Docker authorization is contained in this package.

**Scientific reporting**: task-level dependence and same-AST duplicates can reduce effective sample diversity; report both the raw 100 attempts and unique task/program counts. Public problem contamination cannot be ruled out. Never treat these 50 tasks as a random representative sample or as a blinded benchmark. E3 does not authorize adaptive search, scored tests, generation, repairs, or new Gemini calls.

## Sources for future protocol review

- EvalPlus official evaluator and special oracle: https://github.com/evalplus/evalplus/blob/master/evalplus/evaluate.py and https://github.com/evalplus/evalplus/blob/master/evalplus/eval/_special_oracle.py
- LiveCodeBench official runner: https://github.com/LiveCodeBench/LiveCodeBench
- BigCodeBench official advanced usage: https://github.com/bigcode-project/bigcodebench/blob/main/ADVANCED_USAGE.md

All URLs are references only; **this package makes no network calls**.

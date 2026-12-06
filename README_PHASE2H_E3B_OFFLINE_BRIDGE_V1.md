# Phase 2H-E3B: Offline selected-case bridge and benchmark contract crosswalk v1

## Research status

This package continues **Learning to Find Failures: Adaptive Counterexample Search for LLM-Generated Programs**. It is based on the frozen development-only task selection, E2 recovered acquisition, and E3A candidate staging. It reads the existing trusted MBPP+ export and confirms that each of the **20 selected development tasks** has the same prompt SHA-256 and entry point as the frozen task plan. It builds a byte-reproducible mapping from the **92 statically eligible generated responses** to the 50 development tasks. It does **not** generate reference outputs or execute generated programs.

E3A snapshot manifest SHA-256: `939ea2dadcd8055d51c440466a5fc359648b481935bdf46a4f5098c4deff0faf`.
E2 recovered snapshot manifest SHA-256: `d6107ab8c5771df03986a4de4c8c96534dac7d84fff19274eaabe677a4f9ff3d`.
Original D design plan SHA-256: `e79192f868b97e9df9c0578df1ed7a8b105de9c150e94e8959d5ff4713655cc0`.

The test input bridge uses the exact *previously exported, SHA-sorted and capped* MBPP+ development `plus_inputs`, not all available benchmark tests and not a blind/unseen set. **These are inputs only: the expected outputs are absent**, and the bridge may not be used as an oracle without the official EvalPlus `v0.2.0` evaluation rules and separately checked reference outputs. Even special-oracle tasks are merely flagged; the flag is not a working comparator.

## Install on the Mac

Download `phase2h_e3b_offline_bridge_v1.zip` into `~/Downloads`. The scripts from E3A and earlier phases must already exist in `/Users/jo/projects/Research` and must remain unchanged.

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3b_offline_bridge_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3B_OFFLINE_BRIDGE_V1.txt
.venv/bin/python -m unittest -q test_phase2h_e3b_offline_bridge_v1
.venv/bin/python phase2h_e3b_offline_bridge_v1.py --preflight
```

`--preflight` audits E3A's independently frozen snapshot and selected candidate source records, then re-derives the D task selection and checks the source export. There is no network, API call, reference/candidate execution, Docker, benchmark scoring or new write. Stop on any unexpected hash, source, or input mismatch. Do **not** edit frozen files to force preflight to pass.

Only if all checks pass, perform the complete E3B bridge and snapshot once:

```bash
.venv/bin/python phase2h_e3b_offline_bridge_v1.py --setup-all
```

After the snapshot is verified, prefer read-only:

```bash
.venv/bin/python phase2h_e3b_offline_bridge_v1.py --review
```

`--setup-all` is **write-once**. Do not repeat it after success and do not delete a partial workspace if interrupted. A successful run creates:

- `results/phase2h/e3b_offline_bridge_v1/mbpp_selected_plus_input_bridge_v1.json`: exactly 20 selected MBPP+ input arrays, entry points, per-task counts and explicit missing-output flags.
- `results/phase2h/e3b_offline_bridge_v1/benchmark_test_contract_crosswalk_v1.json`: 50 selected task identities, candidate counts, E2 and E3A lineage and missing official test assets for the three benchmarks.
- `results/phase2h/e3b_offline_bridge_v1/official_oracle_readiness_v1.json`: blockers and fail-closed execution status for each benchmark.
- `results/phase2h/e3b_offline_bridge_v1/plan_v1.json`: deterministic output SHA-256 manifest, independent of the original source file names.
- `~/ResearchEvidence/phase2h_e3b_offline_bridge_v1`: five-entry snapshot including the E3B source and four generated files. The snapshot prints a new manifest SHA-256.

## What this does *not* do

- No model API calls, re-prompts, or generated-code execution.
- No trusted reference-output generation; no oracle execution of official benchmark canonical code.
- No Docker calls, package installation, code repair, or semantic pass/fail claims.
- No private/hidden/unseen/held-out tests; selected MBPP inputs were already accessible in the frozen public export.
- No claim that an AST duplicate or a syntax-valid program is independently correct or incorrect.
- No authorization to run any executable code from Gemini responses or benchmark official source.

## Required *next* work before E3C semantic validation

1. **MBPP+**: install and pin an isolated official EvalPlus evaluator matching version `v0.2.0`, select **only** the 20 development IDs, derive trusted reference outputs for the exact frozen inputs, and verify output comparators (set equivalence, tolerance, not-None and task-specific oracles). Never use naive `==` for every task.
2. **LiveCodeBench**: obtain officially versioned public development tests for the 20 hard problems and pin the I/O parser, case comparator, allowed entrypoint conventions and source revision. The frozen question export **does not carry test I/O**.
3. **BigCodeBench-Hard**: pin official `instruct`-split evaluation harness and the original selected-task test programs, dependency versions and a restricted runtime image, with ground-truth canaries before touching acquired candidates. The original export included library metadata, **not installable dependency locks or test programs**.
4. Independently review execution threat model and approve explicit bounded Docker candidate/reference runs **only after these gates pass**. Docker isolation reduces risk but is not a formal guarantee. Keep generated source untrusted and never execute it on the host.

Scientific accounting: MBPP+ 39, LiveCodeBench 40, BigCodeBench-Hard 13 statically eligible programs. The remaining outcomes are six syntax/encoding errors (one MBPP+ and five BigCodeBench-Hard) and two indeterminate Gemini timeouts (both BigCodeBench-Hard). Twelve same-task AST repeats are preserved and labeled, not deduplicated. The semantic fault yield is **unknown, not zero**.

## Upstream verification references

- EvalPlus official evaluator and special oracle: https://github.com/evalplus/evalplus/blob/master/evalplus/evaluate.py and https://github.com/evalplus/evalplus/blob/master/evalplus/eval/_special_oracle.py
- LiveCodeBench official runner: https://github.com/LiveCodeBench/LiveCodeBench
- BigCodeBench advanced evaluator and environment notes: https://github.com/bigcode-project/bigcodebench/blob/main/ADVANCED_USAGE.md

These are **documentation references only**. This package makes no network requests.

# Phase 2H-C: Guarded verification of 16 prospectively acquired Gemini programs

**Scope:** strictly eight already-reviewed DEVELOPMENT tasks, 16 Gemini candidate source files (`PH2HG-001` to `PH2HG-016`). All prior Phase 2F, Phase 2G, Phase 2H-A and Phase 2H-B evidence remains unchanged. No Gemini API calls, no V3/V4 policy modifications, no official validation/held-out evaluation, no scored benchmark enrollment, and no independent external review.

## Package files

- `phase2h_c_guarded_verify_v1.py` — new, versioned screening runner.
- `test_phase2h_c_guarded_verify_v1.py` — 28 pure/mock tests; does **not** execute model-generated source, Docker or model APIs.
- `README_PHASE2H_C_GUARDED_V1.md` — instructions and limitations.
- `SHA256SUMS_PHASE2H_C_GUARDED_V1.txt` — this package plus pinned predecessor-source hash checks.

This ZIP deliberately does not contain, overwrite or edit the predecessor code or the acquired programs. It checks their exact hashes on your Mac.

## Design and security controls

1. **Read-only acquisition checks:** validate the complete 80-file Phase 2H-B snapshot manifest (`a2447facf07ef735a376873c80c47c50e1c41ae931fea0b61a890e436ef978be`), verify all 16 write-once acquisition records using the exact existing Gemini v2 protocol, and require 16 `RECEIVED`, syntax/entry/signature-valid, distinct candidates. The original OpenAI HTTP 429 error remains separately preserved.
2. **Frozen, separated inputs:** exactly 128 valid development-domain screening inputs per task, frozen before labeling or candidate execution. Per task, 96 `reference_random` plus 32 boundary cases. Inputs are deterministically generated using the pinned Phase 2G-D generator; for `/148`, valid unknown-name strings are additionally sampled to avoid artificially narrow support. Existing Phase 2F exact case values, original seed cases and eight known synthetic calibration witnesses are **excluded by exact equality**. This does not guarantee semantic novelty and biases the screening distribution; record this limitation.
3. **Pre-execution design snapshot:** verifies design code and plan hashes and copies a local snapshot outside the project, without invoking trusted oracle outputs or candidates.
4. **Separate owner permission:** `--authorize` requires an exact interactive phrase and binds the new code hash, exact plan SHA-256 and design snapshot manifest SHA-256. It does not execute any code itself.
5. **Trusted dual-oracle labeling:** `--label`, **only after authorization**, uses the two source-pinned, handwritten Phase 2F oracles. Any disagreement aborts. Labels are write-once and byte-for-byte re-derived during audit and before execution. These oracles were AI-assisted and not independently human validated.
6. **Guarded candidate execution:** `--run-next` or `--run-all` invokes only the original source-pinned `phase2a_validator.docker_execute()`, never imports/executes candidate source on the Mac. Docker flags in that predecessor include `--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--pids-limit=32`, `--memory=128m`, `--memory-swap=128m`, `--cpus=0.5`, unprivileged UID, and an exact pinned Python 3.11 image. These controls reduce risk; they are not a formal containment guarantee.
7. **Budgets and reporting:** up to 128 screening calls/candidate = 2,048, plus at most one separate reproduction call for the first observed semantic mismatch/candidate = 16; **absolute planned maximum 2,064 candidate case calls**. Eight-case batches execute sequentially. Reservations are written before untrusted execution; ambiguous interruptions block retries. Execution errors are classified separately from reproduced value/type mismatches. No behavior not sampled by the 128 inputs is established.
8. **Later search:** do not give screening inputs, labels or observed failure arguments to the counterexample-search baselines or the learned controller. Prospective verification is **development-only recruitment**, and selection by boundary-rich screening has bias. Do not admit any found fault to a scored benchmark without a separately reviewed freeze and new execution permission.

## Installation on macOS / VS Code

Download the ZIP through ChatGPT and confirm it is physically under `~/Downloads`; `unzip` cannot use a ChatGPT sandbox link directly.

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_c_guarded_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_C_GUARDED_V1.txt
.venv/bin/python -m unittest -v test_phase2h_c_guarded_verify_v1
```

## Phase 2H-C DESIGN ONLY: run these now

```bash
.venv/bin/python phase2h_c_guarded_verify_v1.py --preflight
.venv/bin/python phase2h_c_guarded_verify_v1.py --prepare
.venv/bin/python phase2h_c_guarded_verify_v1.py --verify
.venv/bin/python phase2h_c_guarded_verify_v1.py --dry-run
.venv/bin/python phase2h_c_guarded_verify_v1.py --snapshot-design
```

**Stop after `--snapshot-design` and review the hashes, the frozen 128-case-per-task design, source provenance and the experimental bias.** Only these commands are currently recommended. No generated program or Docker worker executes during them. The inputs build calls trusted *input/domain* functions, but does not call `oracle_pair` or run candidates.

## Separate execution approval and later operation (NOT YET APPROVED)

After the owner explicitly reviews this exact design and accepts the resource budget, authorize with a *separate action*:

```bash
.venv/bin/python phase2h_c_guarded_verify_v1.py --authorize
```

The exact confirmation will be shown interactively:

```text
AUTHORIZE PHASE 2H-C 2064 GUARDED CASE CALLS
```

Then trusted label computation, followed by ONE guarded candidate, audit, and only after reviewing the result, the remaining candidates:

```bash
.venv/bin/python phase2h_c_guarded_verify_v1.py --label
.venv/bin/python phase2h_c_guarded_verify_v1.py --run-next
.venv/bin/python phase2h_c_guarded_verify_v1.py --audit
# AFTER reviewing the first candidate and confirming continuing authorization:
.venv/bin/python phase2h_c_guarded_verify_v1.py --run-all
.venv/bin/python phase2h_c_guarded_verify_v1.py --audit
.venv/bin/python phase2h_c_guarded_verify_v1.py --snapshot-results
```

`--run-all` is sequential. It refuses to repeat an attempt if a reservation exists without a report. If any command fails, **preserve the exact terminal output and files; do not delete, overwrite or rerun an ambiguous execution.** If Docker is unavailable, repair Docker Desktop locally before execution; the pre-execution design requires no Docker availability.

## Output paths

Active design and results (new directory):

```
results/phase2h/verification_gemini_v1/
  inputs_v1.json
  plan_v1.json
  authorization_v1.json           # only after separate permission
  labels_v1.json                  # only after authorization
  attempts/PH2HG-001/...           # only after guarded execution
```

Local snapshots are hash-verified copies; they are **not** immutable or off-device backups:

```
~/ResearchEvidence/phase2h_c_gemini_design_v1
~/ResearchEvidence/phase2h_c_gemini_results_v1
```

## Interpretation

`reproduced_semantic_mismatch_development_only` indicates the candidate returned a wrong value or Python type on a valid bounded development input and the mismatch recurred under the separate guarded replay. `no_failure_detected_in_128_cases` is NOT a correctness proof. Runtime errors and timeouts are recorded separately. All 16 candidates remain in the study denominator even if no fault is found. Historical AI-authored dual oracles and the finite input distribution limit inference. Independent human agreement and blind task-disjoint generalization have **not** been established.

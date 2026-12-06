# Phase 2H-E3G — Explicitly approved, trusted Docker runtime smoke canaries

**Scope:** This package implements a *small real Docker runtime smoke test* behind a separate owner-approval file. It is **not** an MBPP+ evaluator, does **not** execute a Gemini candidate or official canonical solution, and does **not** measure semantic fault yield. It never contacts Gemini or downloads/pulls images. The only code executed in containers is a **single hardcoded, reviewed, trusted Python script** inside the E3G runner.

## Real predecessor state (provided by user)

- E3F **actual Mac snapshot** SHA-256: `f77e6e24fefcd606eae7f60be23e793c0926a11af666161439631ee8759bd164`.
- Frozen E3E snapshot SHA-256: `05e32b6001ef1f55b7e84a69cbdd315d70c893fa17f68772a1e685e80408e121`.
- Pinned Phase 2A validator SHA-256: `3caa9b9ac001b6dbf27a965def79ecf9ccaddf56496d16ff0bcf736e253bd13c`.
- **Exact local Docker image**: `python:3.11-slim@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535` on Linux ARM64, verified by E3F's metadata audit.
- E3F dynamically executed **zero** containers; E3G has not been tested on the user's Mac.

## What E3G actually tests

Four fixed trusted controls, each in a *separate* container under identical hardening settings:

1. `correct`: returns 42 from a known arithmetic operation; host checks exact expected value.
2. `incorrect`: deliberately returns 63 instead of the reference answer 42; host checks that the wrong result is recognized. **This does not verify the official EvalPlus comparator.**
3. `network_denied`: attempts a one-second TCP connect to a public test address (1.1.1.1:443) inside a `--network=none` container; host expects connection failure.
4. `timeout`: spins in a trusted busy loop; host enforces a six-second wall-clock subprocess deadline and attempts named-container cleanup. **This does not prove the Phase 2A three-second per-case timeout or sandbox isolation.**

All container invocations use `--pull=never`, the exact digest-pinned image, `--rm`, `-i`, `--network=none`, `--read-only`, nonroot UID/GID 65534, dropped capabilities, seccomp enabled on host, no-new-privileges, constrained pids/memory/cpu/ulimits, and a 16-MB `/tmp` tmpfs. **No host filesystem mounts, Docker socket mounts or user-provided code** are allowed. Docker isolation is a risk mitigation, not a formal confinement guarantee.

Unexpected case status causes **fail-closed stop**, with remaining cases `NOT_ATTEMPTED`. Every attempt is preceded by a write-once reservation. There are **no silent reruns**, including after interrupted or ambiguous Docker execution. The results freeze in a new separately versioned snapshot; earlier E2/E3A–F evidence is unchanged.

## Install and verify safely (no Docker run)

Download the zip to `~/Downloads`:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3g_trusted_docker_smoke_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3G_TRUSTED_DOCKER_SMOKE_V1.txt
.venv/bin/python -m unittest -q test_phase2h_e3g_trusted_docker_smoke_v1
.venv/bin/python phase2h_e3g_trusted_docker_smoke_v1.py --preflight
```

The `--preflight` command validates E3F's frozen snapshot and revisits *read-only Docker metadata*, printing the E3G runner source SHA-256 and four intended case names. It makes no Docker `run`/`pull` calls and does not create E3G files.

**Stop here pending separate owner authorization** for four **hardcoded trusted-only** Docker smoke canaries. The prior E3F output, mere installation, or a user running preflight **does not count as consent**. The eventual approval file must be created by the owner separately after understanding the exact scope. The file defaults to `owner_approves_docker_run: false`; it must include the current runner SHA-256 and an explicit UTC timestamp. The `--run` mode refuses to start without a valid, in-scope approval file, and refuses to run twice.

For later owner review (this command only prints a template; it does not authorize or execute):

```bash
.venv/bin/python phase2h_e3g_trusted_docker_smoke_v1.py --authorization-template
```

**Do not change the approval flag or invoke `--run` without separate informed consent.** After approval, the full execution instructions can be provided and reviewed against the fresh preflight output. No candidate-generated code may be run as part of E3G.

## QA limits

The package passed **49 offline tests**, combining **31 E3G tests** with **18 prior E3F tests**. Tests use mocked Docker subprocesses; simulated write-once snapshots appear under temporary directories. These tests do not prove that runtime controls work on the actual user's Mac. The QA setup never invokes Docker run or pulls images.

## Milestones still pending after E3G

- Pin and validate EvalPlus's actual Python 3.11 dependency environment (the slim image has no EvalPlus installed).
- Build an official 20-task subset adapter without contaminating the 378-task EvalPlus reference-output cache.
- Separately approve and evaluate **official canonical and deliberately incorrect reference canaries** inside appropriate restricted containers, including special comparators and reproducibility checks.
- Only after successful comparator/reference canaries, separately authorize Gemini candidate execution for the 39 MBPP+ staged candidates.
- Later handle LiveCodeBench and BigCodeBench-Hard using their distinct official evaluator contracts.

A smoke-test PASS is **not** a correctness measurement and does not unblock candidate execution automatically.

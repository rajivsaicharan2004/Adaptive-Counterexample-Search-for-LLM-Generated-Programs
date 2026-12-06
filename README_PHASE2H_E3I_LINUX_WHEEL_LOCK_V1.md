# Phase 2H-E3I v1 — Reproducible Linux ARM64 EvalPlus dependency wheel lock (offline preparation)

Research project: **Learning to Find Failures: Adaptive Counterexample Search for LLM-Generated Programs**.

This package prepares a **hash-pinned, Linux ARM64 CPython 3.11 dependency bundle** for our exact selected 20-task MBPP+ cohort. It does NOT construct an image, install packages, execute official EvalPlus, run any reference or Gemini source, or authorize the next experiment. Those actions require a **new, distinct owner approval** after the resulting lock and Dockerfile are reviewed.

## Why this phase exists

The Mac has `evalplus==0.3.1`, NumPy and other dependencies installed in `.venv`; however, that macOS ARM64 environment does not mean the frozen Docker image contains those packages. E3G v1.1 tested four hardcoded runtime controls; it did not test an EvalPlus installation. E3H completed and froze the source-only selected-task adapter at snapshot `7b8e3f3453de303dd805c39b01a1d07e5edd010161b606e20ed5cb8a2931d4ca`.

The official EvalPlus **0.3.1** wheel published on PyPI has SHA-256 `cd601debb67419113d10ac5c3317689d847f27de5d8cf3837975f3cab571b75d`. Source: https://pypi.org/project/evalplus/0.3.1/. (A matching wheel hash proves byte identity with that wheel; it does not make all dependencies safe.)

E3I uses the existing verified Docker base image:

`python@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535`

It generates a deterministic requirements lock using `--hash=sha256:...` for **every wheel**, and an offline multi-stage Dockerfile that would install only those wheels. It does NOT call Docker build or pip install.

## Files

- `phase2h_e3i_linux_wheel_lock_v1.py`: offline preflight, wheel download plan, read-only wheelhouse audit, write-once stage and review. None of these commands run Docker or EvalPlus.
- `test_phase2h_e3i_linux_wheel_lock_v1.py`: 23 synthetic offline tests (fake two-wheel fixture; these tests do not prove actual dependencies are downloaded).
- `README_PHASE2H_E3I_LINUX_WHEEL_LOCK_V1.md`: this file.
- `SHA256SUMS_PHASE2H_E3I_LINUX_WHEEL_LOCK_V1.txt`: checksums, plus frozen E3H adapter source checksum.

If any step reports failure, preserve its output and stop. Do not alter previous snapshots or fill gaps with macOS wheels, source distributions or an unpinned `pip install`.

## Step 1 — install and verify (no network, Docker or benchmark execution)

From your Mac project root:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3i_linux_wheel_lock_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3I_LINUX_WHEEL_LOCK_V1.txt
.venv/bin/python -m unittest -q test_phase2h_e3i_linux_wheel_lock_v1
.venv/bin/python phase2h_e3i_linux_wheel_lock_v1.py --preflight
```

Expected preflight marker: `PHASE 2H-E3I HISTORICAL E3H + HOST METADATA: READ-ONLY PASS`.

## Step 2 — acquire Linux ARM64 wheels (network download, but no installation/execution)

See the exact acquisition command:

```bash
.venv/bin/python phase2h_e3i_linux_wheel_lock_v1.py --download-plan
```

You may then run the printed `pip download` command. This **downloads packages over the network** from the configured pip index. It does not import or install them. Check the index is the intended PyPI provider before running. The **full EvalPlus 0.3.1 dependency graph can be large**, including NLP/ML libraries which are unnecessary for the final restricted evaluator but are declared as distribution dependencies. A failed wheel resolution is a blocker, not a reason to use source distributions silently.

Wheelhouse path suggested by the plan:

`$HOME/ResearchEvidence/official_wheels/e3i_linux_arm64/wheels`

The command targets **CPython 3.11 / Linux aarch64 manylinux wheels**. The script rejects macOS wheels, duplicate distributions, missing active dependencies, mismatching metadata, mismatching official EvalPlus wheel hash and unexpected archives.

## Step 3 — inspect wheelhouse before freezing it

```bash
WHEELS="$HOME/ResearchEvidence/official_wheels/e3i_linux_arm64/wheels"
.venv/bin/python phase2h_e3i_linux_wheel_lock_v1.py --audit-wheelhouse --wheelhouse "$WHEELS"
```

Expected marker: `PHASE 2H-E3I LINUX ARM64 WHEELHOUSE: OFFLINE AUDIT PASS`. This is **only a metadata and archive-hash check**; it does not establish that packages import or run correctly inside Linux. It checks active Python 3.11 Linux dependency requirements using wheel METADATA and `packaging`.

## Step 4 — freeze deterministic evidence (only after the audit passes)

```bash
.venv/bin/python phase2h_e3i_linux_wheel_lock_v1.py --stage --wheelhouse "$WHEELS"
.venv/bin/python phase2h_e3i_linux_wheel_lock_v1.py --review --wheelhouse "$WHEELS"
```

The write-once result is created under:

`/Users/jo/projects/Research/results/phase2h/e3i_linux_wheel_lock_v1`

The independent snapshot is created under:

`/Users/jo/ResearchEvidence/phase2h_e3i_linux_wheel_lock_v1`

It contains source and manifest hashes, the complete per-wheel SHA-256 inventory, `requirements.lock` and a Dockerfile recipe. The wheel bytes stay in the separately preserved source wheelhouse; the `--review` rechecks them. The snapshot cannot be silently overwritten.

## What is deliberately NOT included

- No built image, image digest, or successful Linux EvalPlus import claim.
- No official reference-output computation, no cache access, no 20-task evaluation, no semantic fault counts.
- No approval to run `docker build` (which performs package installation steps), `docker run`, official reference canaries, or Gemini solutions.
- The generated Dockerfile is **an unexecuted proposal**, not an audited image. The eventual image needs a *new* SHA-256 provenance record, dependency import checks, network-disabled sandbox settings and owner authorization.

After you share E3I's real `--audit-wheelhouse` and (if it passes) `--review` results, we can prepare the separately approved image build and trusted official reference-canary experiment. The E3G four-smoke-test authorization does not carry forward.

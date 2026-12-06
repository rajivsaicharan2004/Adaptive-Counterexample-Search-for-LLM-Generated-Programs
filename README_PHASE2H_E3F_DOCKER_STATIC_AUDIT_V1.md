# Phase 2H-E3F — read-only pinned Docker runtime audit

This phase checks whether the exact **previously pinned** Phase 2A Docker image and execution-policy source are available on the research Mac. **It does not run a container or program**, and it does not implement or authorize semantic canaries. The benchmark-native EvalPlus selected-task adapter and comparator still require independent correctness validation before candidate testing.

## Known real evidence (do not confuse with offline fixtures)

- E3E snapshot SHA-256: `05e32b6001ef1f55b7e84a69cbdd315d70c893fa17f68772a1e685e80408e121`.
- E3E task cohort: 20 development MBPP+ tasks, linked to 39 statically eligible Gemini candidates; no candidate executed.
- Existing `phase2a_validator.py` SHA-256: `3caa9b9ac001b6dbf27a965def79ecf9ccaddf56496d16ff0bcf736e253bd13c`.
- Docker Client/Server 29.9.3, daemon Linux ARM64, seccomp reported in user's command output. These observations do **not** prove an exact image digest is present, nor do they prove runtime isolation.
- `docker image ls --digests` showed a local `python:3.11-slim` image with repository digest beginning `07d482...`. **Do not assume it equals the digest literal in Phase 2A's `IMAGE` constant**; this audit discovers that reference directly from the pinned source and asks Docker to inspect it.

## What the auditor does

1. Reads the actual E3E write-once manifest and verifies the original frozen E3E snapshot SHA-256 and the current E3E runner's equality with its frozen copy.
2. Checks the exact pinned Phase 2A validator's SHA-256; parses its Python AST as text **without importing** it; extracts the literal digest-addressed image and verifies an allowlisted set of Docker hardening arguments. This is static source inspection, not a dynamic confinement proof.
3. Runs only two local metadata commands with a 25-second timeout:
   - `docker info --format '{{json .}}'`
   - `docker image inspect '<exact pinned IMAGE>' --format '{{json .}}'`
4. Rejects missing or unpinned images, unexpected OS/architecture, missing seccomp report, altered sources, and tampered frozen evidence. **Never** invokes `docker pull`, `docker run`, `docker create`, `docker exec`, `docker build`, network APIs, or candidate/reference execution.
5. Stages two read-only audit JSON artifacts. The optional `--setup-all` makes a write-once evidence snapshot, without changing earlier phases.

The static audit is intentionally narrower than an authorization decision. Even if it passes, runtime containment, official EvalPlus comparator semantics, ground-truth canaries, subset cache isolation, and candidate behavior remain unverified. Docker isolation mitigates risk but is not a formal security guarantee.

## Install

Download `phase2h_e3f_docker_static_audit_v1.zip` to Downloads and run on the existing research Mac:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3f_docker_static_audit_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3F_DOCKER_STATIC_AUDIT_V1.txt
.venv/bin/python -m unittest -q test_phase2h_e3f_docker_static_audit_v1
```

The Python tests are all offline fixtures; they do not run Docker. They do not prove success on your Mac. Only the following preflight exercises local Docker's **metadata inspection**:

```bash
.venv/bin/python phase2h_e3f_docker_static_audit_v1.py --preflight
```

If preflight fails with `Docker metadata inspect failed`, **STOP**. Do not pull or retag a different image automatically. Capture the printed error and the exact pinned image literal for review. Any mismatch between tag digest, platform-specific image and manifest must be resolved and documented before a runtime canary.

## Freeze only after a real preflight PASS

```bash
.venv/bin/python phase2h_e3f_docker_static_audit_v1.py --setup-all
.venv/bin/python phase2h_e3f_docker_static_audit_v1.py --review
```

`--setup-all` is intentionally one-shot. The snapshot is written outside the source tree to:

`/Users/jo/ResearchEvidence/phase2h_e3f_docker_static_audit_v1`

**Preserve** its printed manifest SHA-256 and do not overwrite the frozen directory. `--review` will fail if Docker metadata/source evidence has drifted. This is intentional and should trigger a separate review rather than silent normalization.

## What remains before an actual canary

- Design and independently review a selected-20-task EvalPlus adapter that retains official `get_groundtruth`, `check_correctness`, `untrusted_check`, datatype handling and special-oracle behavior, without writing partial outputs under the full-dataset cache key.
- Pin the canary's exact runtime environment and dependency lock, and prove compatibility on Linux ARM64. The bare `python:3.11-slim` image is **not itself an EvalPlus environment**; a source-hash match of the older HumanEval validator does not establish MBPP+ test compatibility.
- Request a **new explicit owner authorization** to run bounded official canonical and deliberately incorrect **trusted canaries**, recording infrastructure failures separately from semantic outcomes.
- Test positive/negative oracle controls, wall-clock/CPU/memory timeout and crash handling, cache isolation, and replay reproducibility. Only after those pass, separately request permission for the 39 Gemini candidates.
- Keep holdout/private/reserved tasks outside the development tests; no actual semantic fault yield has yet been measured.

Official evaluator repository: https://github.com/evalplus/evalplus

## QA record

The package unit tests use inert Python fixtures and mocked Docker JSON responses. The snapshot test creates a **temporary simulated** ResearchEvidence location. Its checksum is not the user's research snapshot. The ZIP includes only the new E3F runner, its unit tests, this README and their SHA-256 checksums. No older scripts are modified or replaced.

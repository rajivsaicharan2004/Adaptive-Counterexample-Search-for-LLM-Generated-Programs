# Phase 2G — Guarded Witness Validator (v1)

This is a **separate development-only calibration utility**, not a new experiment. Its purpose is to check **eight already-known synthetic mutants**. The witness list, oracle source, mutant source, Phase 2F baseline, and protocol are all SHA-256 pinned.

## Install without overwriting existing code

From `/Users/jo/projects/Research`:

```bash
unzip -n ~/Downloads/phase2g_guarded_witness_validator_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2G_WITNESS_VALIDATOR_V1.txt
.venv/bin/python test_phase2g_guarded_witness_validator_v1.py
.venv/bin/python phase2g_guarded_witness_validator_v1.py --preflight
```

**Stop here.** The validator refuses to run Docker without a separately reviewed owner authorization record (`results/phase2g/phase2g_witness_validation_authorization_v1.json`) that binds the exact protocol, witnesses, and runner SHA-256. The current protocol is explicitly `DRAFT_NOT_AUTHORIZED_FOR_EXECUTION`.

No `--run` command is provided at this stage. First review the runner's implementation and protocol, confirm Docker's isolation requirements, then issue a new, explicitly authorized record. Do not alter the original Phase 2F or V3 code.

## Runner safety properties

- `--preflight` performs **read-only hash and schema checks**. No Docker, oracle import, candidate execution, or network.
- When separately authorized, `--run` invokes only two source-hashed **trusted** Python modules in a Docker image pinned by digest, never a generated candidate.
- Docker runs with no network, read-only root filesystem, all capabilities dropped, no privilege escalation, fixed CPU/memory/PID limits, unprivileged user, and exactly two **read-only individual-file binds**. No repository or dataset directory is mounted.
- One witness per container, 5-second internal execution alarm, 20-second outer process timeout (allowing Docker start overhead); no retries.
- Creates a fail-closed exclusive run intent before witness execution; writes one exclusive evidence report, including incomplete/error outcomes. No automatic re-run.
- Reports are calibration of **known** synthetic defects and must never be reported as blind-search improvements.

## Limitations / review requirements

No Docker integration test has been performed in the user's Mac environment. Inspect the complete runner and verify `docker image inspect` returns the pinned image before authorization. The unit tests are offline structural tests, not execution correctness. Execution results can be influenced by Docker startup/infrastructure and must be reported separately from semantic failures. The draft's 24-call budget means 8 witness cases x 3 top-level functions (2 oracles + 1 mutant), not calls those functions make internally.

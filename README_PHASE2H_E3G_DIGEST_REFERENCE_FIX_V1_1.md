# Phase 2H-E3G v1.1 — Docker repository-digest reference correction

**Scope:** A versioned, fail-closed correction for the real Mac E3G preflight. The original E3F and E3G v1 files and all frozen snapshots are unchanged. This script does not run trusted canaries in its preflight mode. It cannot run any canary without a distinct, owner-written v1.1 authorization file.

## Why v1 failed

The user's Docker diagnostics (desktop-linux, Linux ARM64) show:

- `docker image inspect python:3.11-slim` resolves to image config ID `sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535`.
- `RepoDigests` contains `python@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535`.
- `docker image inspect python@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535` succeeds.
- `docker image inspect python:3.11-slim@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535` fails.

The original Phase 2A source uses the latter reference and must remain hash-frozen. E3F recorded this historical image reference. E3G v1 needlessly called `E3F.verify()` during its live preflight, which attempted the failing reference again. Docker **image ID and repository digest identify different objects**; this revision checks both fields independently even though their recorded hexadecimal values happen to match on this host.

E3G v1.1 **does not edit, retag, pull or replace the image**. It performs a historical frozen E3F snapshot verification, followed by independent live Docker metadata inspections using `python@sha256:...`. Every authorized E3G v1.1 Docker run also uses this same repository-digest reference and `--pull=never`.

The original `phase2a_validator.py` still uses `python:3.11-slim@sha256:...`. This correction does **not** certify that legacy runtime as operational for future executions; fix the legacy validator in a separately reviewed and versioned future stage if needed.

## Historical research pins

- Frozen E3F snapshot SHA-256: `f77e6e24fefcd606eae7f60be23e793c0926a11af666161439631ee8759bd164`.
- Frozen E3E snapshot SHA-256: `05e32b6001ef1f55b7e84a69cbdd315d70c893fa17f68772a1e685e80408e121`.
- Original Phase 2A validator source SHA-256: `3caa9b9ac001b6dbf27a965def79ecf9ccaddf56496d16ff0bcf736e253bd13c`.
- Original E3F source SHA-256: `ca26c9d9fdcb06cab8818dcb221631c6d0e4f22471c602dc168939eb9b0e35fe`.
- Old E3G v1 source SHA-256: `5cd5d11793ad7e0acefec4a6144fed06dd9b03ec4e416e5b6d4c2bc79a892005`.

## Install and check — no containers started

Download the ZIP to Downloads. From the existing research directory:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3g_repo_digest_fix_v1_1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3G_DIGEST_FIX_V1_1.txt
.venv/bin/python -m unittest -q \
  test_phase2h_e3g_trusted_docker_smoke_v1_1 \
  test_phase2h_e3g_repo_digest_fix_v1_1
.venv/bin/python phase2h_e3g_trusted_docker_smoke_v1_1.py --preflight
```

The expected success message is `PHASE 2H-E3G V1.1 READ-ONLY PREFLIGHT: PASS`. It reports the original E3F frozen hash and the matching current image config ID and repository digest. No historical files are changed; the `--preflight` mode does not create E3G files, start Docker containers, execute generated programs or run any model API request.

The 49 offline tests use mocked Docker calls and simulated snapshot directories. Any `PHASE 2H-E3G ... PASS` message printed *within the unit tests* is a fixture result, not a real runtime result.

## Execution remains blocked

E3G v1.1 does contain a four-canary Docker runner, but it defaults to *not authorized*. A new, separately owner-written v1.1 approval file is required. Old v1 approval files will not be accepted due to the schema/phrase, script SHA-256 and image-reference changes. Do not run `--run` or create an approval file until the owner explicitly reviews and authorizes the four trusted-only canaries.

The four hardcoded runtime controls are correct arithmetic, deliberately wrong arithmetic, denied network egress, and an enforced timeout. They do **not** validate the official EvalPlus comparator or any benchmark task. They do **not** authorize reference or Gemini program execution. No automatic retry is allowed after a failed or ambiguous result; write-once reservations are retained.

**After the actual Mac preflight passes:** report the preflight output, then review the separate scope and authorization needed to test only the four hardcoded smoke canaries.

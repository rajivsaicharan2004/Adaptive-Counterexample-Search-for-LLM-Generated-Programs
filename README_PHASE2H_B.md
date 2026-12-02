# Phase 2H-B: Prospective OpenAI Program-Acquisition Pilot v1

**Status: code ready for local review; no new model calls authorized by merely installing the package.** Existing Phase 2H-A and earlier research evidence remain unchanged. Phase 2H-B collects untrusted generated *source as data*, never imports or executes it, and never labels source as faulty.

## Fixed proposed pilot

- Eight reviewed HumanEval DEVELOPMENT tasks: 129, 69, 112, 90, 111, 74, 148, 150.
- Two generation attempts per task, **16 total**; no automatic retries.
- Exact OpenAI Chat Completions snapshot **`gpt-4.1-mini-2025-04-14`**, with text-only prompt, `temperature=0.8` and `1.0`, `top_p=1`, `seed=271001..271016`, `max_completion_tokens=1536`, `store=false`, `n=1`, timeout 45s.
- Reuse *original Phase 2F direct-generation prompts* after verifying them against the primary-cohort artifact manifest. Public examples in those prompts may overlap disclosed calibration witnesses. **This acquisition is development-only and NOT blind.**
- Provider seed is best-effort; identical API behavior is **not** guaranteed. Snapshot/model can be deprecated; check API availability before authorizing.
- Indicative Dec 2026 published rates for this model: $0.40/M input tokens and $1.60/M output tokens. Prices may change. The software cannot impose a hard dollar spending limit; use the provider dashboard independently.
- No historical score, prior candidate code, known witness list, oracle or held-out data passed to the model. Previously sampled prompts and tasks are necessarily not an independent novel task cohort.

## Installation & offline checks on macOS

Download `phase2h_b_full_code_v1.zip` to Downloads. In your project:

```sh
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_b_full_code_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_B_V1.txt
.venv/bin/python -m unittest -v test_phase2h_b_pilot_v1
.venv/bin/python phase2h_b_pilot_v1.py --preflight
```

The pinned project originals and 2H-A local snapshot must match the prior evidence. If the Phase2F original direct prompts are missing or manifest inventory keys differ, **STOP**; do not invent replacements or relax the check.

## Prepare the frozen draft plan, then inspect

These commands are **offline only**, no API key needed:

```sh
.venv/bin/python phase2h_b_pilot_v1.py --prepare
.venv/bin/python phase2h_b_pilot_v1.py --verify
.venv/bin/python phase2h_b_pilot_v1.py --dry-run
.venv/bin/python phase2h_b_pilot_v1.py --snapshot-design
```

`--prepare` writes one protected new directory `results/phase2h/pilot_v1` containing exact source-hash-bound prompt copies and `plan_v1.json`. It refuses overwrite. `--snapshot-design` takes a verified local evidence copy; it is not an immutable/off-device backup. Do not rerun these after success.

**STOP HERE** after these four commands. Share the plan hash and snapshot-manifest hash for review. Preparation/snapshot do **not** grant model execution permission.

## Future, separately approved acquisition (not part of offline setup)

After reviewing exact model availability, spending controls and the frozen plan, the owner may explicitly authorize **only** the described 16 model requests. Authorization is tied to the exact runner source hash and plan:

```sh
.venv/bin/python phase2h_b_pilot_v1.py --authorize
```

This requires typing `AUTHORIZE 16 OPENAI ACQUISITIONS` interactively via `/dev/tty`. It does not make a model call. The owner must confirm any spending risk beforehand. No authorization should be created just because the plan was prepared.

The following **one-request-at-a-time** command is *only* for a future authorized pilot:

```sh
export OPENAI_API_KEY='YOUR_KEY_FROM_SECURE_SOURCE'
.venv/bin/python phase2h_b_pilot_v1.py --acquire-next
.venv/bin/python phase2h_b_pilot_v1.py --audit
```

Never paste an actual API key into ChatGPT, terminal logs, shared project files or screenshots. Do not print it. The script reads `OPENAI_API_KEY` from the environment only, not from `.env`; use a secure secret manager if possible.

Before each HTTP request it writes a unique **write-once reservation**. If a crash/network uncertainty leaves a reservation but no completed entry, **STOP** and preserve it: automatic replay could double-acquire or bias the study. Every response, including API failure and malformed source, retains raw provider bytes, status and token usage where available. Calls are never retried automatically. One command sends at most one request; a total of 16 slots can be consumed. Use `--audit` to inspect outcomes and source/AST duplicate counts. Never modify a recorded attempt or delete a run reservation to retry.

After 16 settled slots, a *separate* `--snapshot-acquisition` preserves raw responses, prompt copies, authorization and provenance. It does **not** confirm any defect or approve scoring.

## Research integrity and limitations

- `phase2h_a_registry_v1.py` statically parses candidate source with `ast.parse` but **never executes** it. Syntax errors, API errors, no-output and duplicates remain in the denominator.
- Candidate source is retained verbatim (no markdown stripping or normalization). AST hashes are syntactic heuristics, not behavioral duplicate proofs. Deduplication against Phase 2F *existing* candidate sources remains a distinct future cohort-eligibility check.
- The success denominator is the number of all acquisition attempts; no API outcome is discarded or selectively redone. Transport failures are retained without retry.
- Novel *fault* confirmation requires a separate pinned sandbox, oracle consensus, controlled discovery witnesses, independent review and new authorization. Scored fault count remains **zero** in this stage.
- Zero access to validation/held-out; V3 quarantine unchanged; no Docker/candidate/oracle execution.
- The tool's local snapshots are not cryptographically signed or off-device immutable.

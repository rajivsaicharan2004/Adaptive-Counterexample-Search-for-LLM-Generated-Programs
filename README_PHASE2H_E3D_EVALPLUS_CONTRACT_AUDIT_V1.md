# Phase 2H-E3D — offline EvalPlus MBPP+ evaluator and original dataset provenance audit

## Research status and scope

E3C's **real Mac** snapshot is verified, with manifest SHA-256 `60467182178b059afa31dbceb1eb133120081a40acba5968eae26433f8fe2b0b`. E3C stages 39 unchanged Gemini sources for 20 selected public-development MBPP+ tasks. It has seven same-task AST repeats. MBPP+ tasks `Mbpp/106`, `Mbpp/409`, and `Mbpp/720` have zero **exported JSON** plus cases in the prior E3B bridge; this does not imply zero official original inputs.

This E3D package **reads** the frozen E3C snapshot, local installed EvalPlus *source files* (without importing the EvalPlus package), and optionally a user-provided original `MbppPlus-v0.2.0` JSONL(.gz) release file. It never invokes candidate Python, reference solutions, comparators, model APIs, Docker, network access, or oracle code. It does not install or download anything.

**Important incompatibility:** EvalPlus's standard full-benchmark evaluator checks that samples cover the tasks in the loaded benchmark. The 39 E3C rows cover only 20 of the 378 MBPP+ v0.2.0 tasks, so the ordinary CLI is not authorized for this file. Later we must audit a selected-task adapter that uses the official task definitions and checking machinery without changing the semantics or silently padding other tasks.

Official references:
- https://github.com/evalplus/evalplus/blob/master/docs/cli.md
- https://github.com/evalplus/evalplus/blob/master/evalplus/evaluate.py
- https://github.com/evalplus/mbppplus_release/releases/tag/v0.2.0 (official 378-task release)

## Install

Download the ZIP to `~/Downloads` and run:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3d_evalplus_contract_audit_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3D_EVALPLUS_CONTRACT_AUDIT_V1.txt
.venv/bin/python -m unittest -q test_phase2h_e3d_evalplus_contract_audit_v1
.venv/bin/python phase2h_e3d_evalplus_contract_audit_v1.py --preflight
```

The `--preflight` command has **no network, model, reference-code, generated-code or Docker execution** and makes no new writes. It verifies the actual E3C snapshot and audits the installed EvalPlus evaluator Python *text/AST*. Check the reported `EvalPlus installed distribution`, `EvalPlus source default MBPP+ release` and the task coverage assertion. A `0.3.1` Python distribution can specify dataset default `v0.2.0`; that alone does not prove that the correct dataset file is installed.

To locate an existing *original* official file, without downloading anything:

```bash
find "$HOME/.cache" -type f \( -iname 'MbppPlus*.jsonl.gz' -o -iname 'MbppPlus*.jsonl' \) -print
```

If the file exists (replace the example path below with the **actual path returned**):

```bash
.venv/bin/python phase2h_e3d_evalplus_contract_audit_v1.py --preflight \
  --dataset-file /ACTUAL/LOCAL/PATH/MbppPlus-v0.2.0.jsonl.gz
```

This reads the dataset file only as inert JSON data, hashes its **raw compressed bytes**, checks the 20 frozen task IDs, prompt SHA-256 and entry points, reports the full record count (expected 378), and reports the number of original base and plus inputs for the previously empty exported tasks. It does **not** deserialize Python-object encodings or run canonical implementations, so even successful identity checks do not validate the oracle.

### When to freeze E3D

Do **not** run `--setup-all` until you've identified the full official v0.2.0 file, independently verified the release provenance, and established the expected exact SHA-256 from a trusted recorded release artifact/manifest. Computing a hash from the same local file is **not independent provenance**.

Then:

```bash
.venv/bin/python phase2h_e3d_evalplus_contract_audit_v1.py --preflight \
  --dataset-file /ACTUAL/LOCAL/PATH/MbppPlus.jsonl.gz \
  --expected-dataset-sha256 YOUR_VERIFIED_64_HEX_DIGEST

.venv/bin/python phase2h_e3d_evalplus_contract_audit_v1.py --setup-all \
  --dataset-file /ACTUAL/LOCAL/PATH/MbppPlus.jsonl.gz \
  --expected-dataset-sha256 YOUR_VERIFIED_64_HEX_DIGEST

.venv/bin/python phase2h_e3d_evalplus_contract_audit_v1.py --review \
  --dataset-file /ACTUAL/LOCAL/PATH/MbppPlus.jsonl.gz \
  --expected-dataset-sha256 YOUR_VERIFIED_64_HEX_DIGEST
```

The write-once freeze refuses missing dataset/pin, non-378-task input corpora, selected-task prompt/entry mismatch, or required local evaluator code preconditions. Its report still records `release_provenance_independently_verified: false` because this offline script cannot itself establish that an operator-provided digest originated from the official release. Keep independent review evidence alongside the report. No candidate execution is authorized.

The write-once snapshot will be under `~/ResearchEvidence/phase2h_e3d_evalplus_contract_audit_v1`. Do not rerun or delete a partial output without investigating first.

## What the audit cannot claim

1. **Not** a semantic pass/fail measurement or official EvalPlus pass@k score.
2. **Not** proof that the official v0.2.0 test input *deserialization* and special oracles match the earlier capped JSON export.
3. **Not** proof of compatibility of Python version, resource/time limits or a Docker image.
4. **Not** permission to run the standard EvalPlus CLI on just 20 tasks or to append invented samples for the other 358 tasks.
5. **Not** evidence that selected public-development tasks are statistically representative of MBPP+ or uncontaminated.

The next research milestone is a version-pinned, restricted selected-task evaluator with independent ground-truth and deliberately incorrect canaries, followed by separately authorized guarded candidate executions. LiveCodeBench and BigCodeBench-Hard still need independent official-contract validation.

## Package validation

The new E3D tests (17) plus original E3C staging tests (12) pass **29/29** using mock input data and an offline synthetic write-once snapshot. The package has **not been run against the user's installed EvalPlus files or Mac datasets**; read-only preflight establishes that.

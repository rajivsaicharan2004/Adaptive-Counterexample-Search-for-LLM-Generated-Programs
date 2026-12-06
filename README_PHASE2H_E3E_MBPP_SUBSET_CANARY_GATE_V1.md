# Phase 2H-E3E — offline selected-task EvalPlus canary gate

**What was actually completed before E3E:** The real Mac's Phase 2H-E3D audit snapshot is verified, manifest SHA-256 `746ab25059db8a3e93394f7b365705e288acbeb5044fb91be57d8c7f6f1aa04b`. The original compressed MBPP+ `v0.2.0` file is SHA-256 `af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63`. The user separately downloaded the publisher's asset and confirmed its bytes matched. This does not create third-party attestation. Twenty public development task prompts and entry-points matched; 39 original statically eligible Gemini solutions were staged by the verified E3C snapshot `60467182178b059afa31dbceb1eb133120081a40acba5968eae26433f8fe2b0b`.

**Why this gate exists:** The standard EvalPlus CLI has a full-dataset task-coverage assertion, so the 39 samples across just 20 of 378 tasks are not a valid full-benchmark submission. A selected-task adapter must retain official semantics, avoid data leakage and require a restricted container. **Especially important:** EvalPlus caches ground-truth outputs under a dataset-content hash; writing reference outputs for only the 20 selected tasks using the original full dataset's cache key could corrupt or mislead later full-benchmark evaluations. An isolated ground-truth cache namespace is mandatory.

## What E3E does

* Re-verifies the *actual* frozen E3D snapshot, recomputes the original E3D offline report against the same installed EvalPlus files and user-specified dataset, and checks exact source hashes.
* Reads the **original full 378-task dataset** as inert JSON and verifies all 20 frozen selected tasks, including their actual base and plus input counts. Does not pickle, evaluate, deserialize, import or execute its contents.
* Statically checks the installed EvalPlus `check_correctness`, `get_groundtruth`, full-coverage assertion, `untrusted_check` call and task-loading interface. These checks are **not** runtime validation of comparison semantics.
* Creates a **hash-only** selected-task manifest, an exact row-by-row mapping to all 39 original Gemini samples and a **proposed** canary protocol. It does not duplicate the original canonical solutions or submitted candidate code in this new E3E output.
* Records explicit nonauthorization for reference execution, candidate execution, model calls and Docker. A successful audit is **NOT** a semantic fault score or permission to run the original EvalPlus CLI on the 39 samples.

## Installation

Place `phase2h_e3e_mbpp_subset_canary_gate_v1.zip` in Downloads. It contains new files only; keep the previously verified E2–E3D scripts in `/Users/jo/projects/Research`.

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e3e_mbpp_subset_canary_gate_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E3E_MBPP_SUBSET_CANARY_GATE_V1.txt
.venv/bin/python -m unittest -q test_phase2h_e3e_mbpp_subset_canary_gate_v1
```

## Read-only preflight

```bash
cd /Users/jo/projects/Research
DATASET="$HOME/ResearchEvidence/official_datasets/mbppplus/v0.2.0/MbppPlus.jsonl.gz"
.venv/bin/python phase2h_e3e_mbpp_subset_canary_gate_v1.py --preflight \
  --dataset-file "$DATASET" \
  --expected-dataset-sha256 af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63
```

The runner fails closed if the E3D snapshot is missing/mismatched, the original dataset bytes differ, any selected input/prompt/entry point differs, the installed EvalPlus source has changed, or candidate provenance disagrees with E3C/E3B.

## Write-once snapshot

Only after the **real Mac** preflight reports `OFFLINE PASS`:

```bash
.venv/bin/python phase2h_e3e_mbpp_subset_canary_gate_v1.py --setup-all \
  --dataset-file "$DATASET" \
  --expected-dataset-sha256 af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63

.venv/bin/python phase2h_e3e_mbpp_subset_canary_gate_v1.py --review \
  --dataset-file "$DATASET" \
  --expected-dataset-sha256 af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63
```

Snapshot destination: `~/ResearchEvidence/phase2h_e3e_mbpp_subset_canary_gate_v1`. Once frozen, do not overwrite or delete. On any failed preflight, **do not run** setup.

## Next controlled step (not provided/authorized by E3E)

Implement a separate, reviewable selected-20-task adapter that reuses official `check_correctness` and `untrusted_check` semantics. In a pinned **digest-addressed**, network-disabled, non-root, read-only Docker environment, first prove official canonical solutions pass and deliberately wrong canaries fail (including relevant special oracles), and verify timeout/resource guards and cache isolation. Explicit owner approval is required first for reference-canary execution and separately for generated candidate execution. Do not execute candidates on the host. Do not run the ordinary EvalPlus full-dataset CLI against the partial sample file. Only public development task IDs are in scope; reserved/heldout tasks remain untouched.

Official sources consulted (read-only):
- https://github.com/evalplus/evalplus/blob/master/evalplus/evaluate.py
- https://github.com/evalplus/evalplus/blob/master/evalplus/data/mbpp.py
- https://github.com/evalplus/evalplus/blob/master/evalplus/eval/_special_oracle.py
- https://github.com/evalplus/mbppplus_release/releases/tag/v0.2.0

## Package QA

Offline mock/fixture testing only; all tests avoid real EvalPlus imports, Docker, network, reference-code execution and candidate-code execution. **Do not infer success on the user's Mac from simulated tests.** Run the read-only preflight above to confirm against real frozen evidence.

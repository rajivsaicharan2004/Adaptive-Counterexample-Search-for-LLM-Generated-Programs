# Phase 2H-D: Hugging Face Parquet exporter repair, v1.1

## Reason for repair

Original Phase 2H-D exporter `phase2h_d_dataset_export_v1.py` tried `datasets.load_dataset` on `livecodebench/code_generation_lite` at its `main` branch. This repository contains `code_generation_lite.py`, a legacy dataset script. With the user's Hugging Face `datasets` 5.2.0, loading fails with: `RuntimeError: Dataset scripts are no longer supported, but found code_generation_lite.py`.

**Never downgrade datasets or `trust_remote_code=True` to work around this.** Instead, v1.1 uses official dataset Parquet files at explicitly resolved immutable commit SHAs; metadata is read by a strict column allowlist. The original code files and already-created HumanEval+/MBPP+ exports remain unchanged. The original experimental findings, Phase 2H-C results, and V3/V4 restrictions remain frozen.

## Two NEW files, and their roles

- `phase2h_d_dataset_export_v1_1.py`: repair of external HF data intake only. Legacy EvalPlus exports are not re-created. For LiveCodeBench, it uses the official Hugging Face Parquet conversion at immutable commit `a16d03780493b939b3601fb9da2ac3ed2b23caa2`, configuration `release_v2`, files `release_v2/test-00000-of-00004.parquet` etc. For BigCodeBench-Hard, it resolves the current official repo commit once and reads `data/v0.1.4-00000-of-00001.parquet`. It saves only a fixed set of task-description/entry-point fields.
- `phase2h_d_unified_design_v1_1.py`: versioned unified plan accepting mixed but strictly pinned exporter provenance (v1 for HumanEval+/MBPP+, v1.1 for LiveCodeBench/BigCodeBench); prepares a **new** output directory and **new** snapshot directory. Does not modify the original v1 plan or snapshot.
- `test_phase2h_d_hotfix_v1_1.py`: offline adapter mock tests, source hash checks, provenance mixing and tamper controls, new design rederivation/snapshot.
- `SHA256SUMS_PHASE2H_D_HOTFIX_V1_1.txt`: new file checksums and exact predecessor source pins.

The older external downloads were successfully exported before the LiveCodeBench failure:
- `humaneval_plus` v0.1.10: 8 task rows; exported SHA256 `b54067d19b74601bd08a28971e59f55934bf9302cce9958eb7d196cab723fe66`.
- `mbpp_plus` v0.2.0: 378 rows; exported SHA256 `e8b8dbc0be9d557781f3938576de28c1939fafc8f2d567c88a770d3608103e72`.

These values were copied from the user's terminal evidence, not independently downloaded here. They will be verified on the Mac by the read-once checks.

## Install on Mac in the existing project

Download `phase2h_d_hotfix_v1_1.zip` to the Downloads folder. Then:

```bash
cd /Users/jo/projects/Research
ls -lh ~/Downloads/phase2h_d_hotfix_v1_1.zip
unzip -n ~/Downloads/phase2h_d_hotfix_v1_1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_D_HOTFIX_V1_1.txt
.venv/bin/python -m unittest -v test_phase2h_d_unified_v1 test_phase2h_d_hotfix_v1_1
.venv/bin/python phase2h_d_dataset_export_v1_1.py --status
.venv/bin/python phase2h_d_unified_design_v1_1.py --preflight
```

Expected: 58 offline tests passing in the verified fixture. None of these commands runs candidate code or calls Gemini.

## Fetch the remaining datasets sequentially

The v1.1 `--fetch-all` checks the two existing exports against their original pinned exporter SHA and data SHA, **preserves** them, and downloads only missing exports, in sequence:

```bash
.venv/bin/python phase2h_d_dataset_export_v1_1.py --fetch-all
.venv/bin/python phase2h_d_dataset_export_v1_1.py --status
```

Alternatively, to diagnose failures one source at a time, run:

```bash
.venv/bin/python phase2h_d_dataset_export_v1_1.py --fetch-source livecodebench
.venv/bin/python phase2h_d_dataset_export_v1_1.py --fetch-source bigcodebench_hard
```

Do not run `--fetch-all` or `--fetch-source` repeatedly after a successful write-once export. If any source fails, examine `--status` and the exact error first. Do not delete, edit, or overwrite prior files.

**Bandwidth warning:** LiveCodeBench's `release_v2` Parquet files may total ~1.9 GB. The script downloads the first official shard and only downloads successive shards if fewer than 48 rows were obtained. The first shard is reported as ~82 MB by Hugging Face. Disk cache may physically hold official Parquet shards containing hidden test data, but the exporter reads only selected question metadata columns and exports **no hidden tests or solutions**. Keep the HF cache excluded from any model prompt, retrieval/indexing, or scored adaptive-search benchmark. This download and its commit cannot be fully verified offline; if the remote commit/shard is unavailable, stop and report the exact error. The user should review data terms for intended use.

## New v1.1 offline unified design (after all four source exports exist)

```bash
.venv/bin/python phase2h_d_unified_design_v1_1.py --prepare
.venv/bin/python phase2h_d_unified_design_v1_1.py --verify
.venv/bin/python phase2h_d_unified_design_v1_1.py --report
.venv/bin/python phase2h_d_unified_design_v1_1.py --snapshot-design
```

New write-once output: `results/phase2h/unified_fault_yield_design_v1_1/`.
New snapshot: `/Users/jo/ResearchEvidence/phase2h_d_unified_design_v1_1/`.

The v1.1 snapshot includes both original and new exporter/designer source files and mixed-provenance data; it never alters any v1 source artifact or previously frozen evidence. Test sources come from official repositories but must still undergo independent format/contract review before any guarded execution.

## Mandatory stop

At `PHASE 2H-D UNIFIED DESIGN SNAPSHOT: VERIFIED`, **STOP** and share the actual v1.1 plan SHA, external export SHA values, and snapshot manifest SHA. This package performs no Gemini API request, generates no new programs, does not execute candidate/test code, does not use Docker, does not validate oracle outputs and does not authorize search scoring. Estimated 100 Gemini acquisition calls remain merely proposed.

## Scientific caveats

- LiveCodeBench Parquet version is official converted data at a different immutable commit from the legacy `main` branch; the provenance says so. `release_v2` is older (through May 2024) and not guaranteed uncontaminated for a 2026 Gemini model.
- BigCodeBench resolves its current commit at fetch time and records it exactly; the pinned `v0.1.4` split is preserved.
- Selection of first N rows is temporally/source-order biased; **not** a random population sample, and reserved samples are not independent private held-out tests.
- Phase 2H-C's 0/16 observed faults in 2,048 cases is preserved, not reinterpreted as proof of correctness.
- Do not use known fault-revealing inputs or screening labels as future scored adaptive-controller search seeds.

References:
- https://huggingface.co/datasets/livecodebench/code_generation_lite/discussions/7
- https://huggingface.co/datasets/livecodebench/code_generation_lite/tree/a16d03780493b939b3601fb9da2ac3ed2b23caa2/release_v2
- https://huggingface.co/datasets/bigcode/bigcodebench-hard/tree/main/data

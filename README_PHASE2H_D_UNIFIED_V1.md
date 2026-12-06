# Phase 2H-D v1: Unified multi-benchmark fault-yield DESIGN / intake

**Research project:** Learning to Find Failures: Adaptive Counterexample Search for LLM-Generated Programs.

**This package is a REAL offline dataset-intake/design implementation, not a four-benchmark evaluator.** It has adapters for HumanEval+, MBPP+, LiveCodeBench and BigCodeBench-Hard; a five-family custom-generator stratum (40 records per task, including 8 proposed metamorphic pairs); frozen-source checks; provenance and integrity validation; non-overlap checks against the completed Phase 2H-C screening; a deterministic pilot selection; a write-once design; and a local hash-verified snapshot. It DOES NOT acquire Gemini solutions or execute generated programs, benchmark tests, official oracles, Docker, or scored searches. Those require new reviewed designs and separate authorizations.

## What the prior evidence actually says

- Frozen Phase 2H-C result: 16/16 Gemini candidates received and syntax/signature screened, with **0 observed faults in 2,048 guarded cases**. This is a finite no-detected-failure result, not a correctness proof.
- Phase 2H-C results manifest: `c3a95541534782ea8037cb203d8e51772d2de346b8c8d0aef85c2c4115809ad0` at `~/ResearchEvidence/phase2h_c_gemini_results_v1`.
- Phase 2H-C plan: `bd13795faedf1a751cd06e34f64004399fc05e90f163d8dc8fb57d7c63afe1fd`.
- Phase 2H-C inputs: `af4df11787e46fc27577e4d40833887fce9fbcf7da7c1997875d92df7082fc4f`.
- The predecessor evidence and V3/V4 restrictions are **read-only**. This package does not modify, delete, rerequest or reevaluate the original cohort.

## Dataset adapters and honest execution limitations

| Dataset | Export source / pinned version | Pilot intake | Execution status |
|---|---|---|---|
| HumanEval+ | EvalPlus release `v0.1.10` | Original **8 HumanEval tasks**, filter EvalPlus `plus_input` to our exact Phase 2G-D development-domain constraints, exclude repeated prior Phase 2H-C inputs, cap external cases to 128/task | Requires independent task-contract review and **new** guarded execution authorization; candidate code is NOT executed in this package |
| MBPP+ | EvalPlus release `v0.2.0` | 20 new development tasks + 5 reserved tasks from versioned export | New Gemini acquisitions, valid oracle/test protocol and execution authorization needed |
| LiveCodeBench | HF `livecodebench/code_generation_lite`, config `release_v2`, split `test`, exact resolved HF commit SHA | First 48 exported items, hash-ranked: 20 development + 5 reserved | Needs a new pinned **stdin/stdout and/or class/method** evaluator; cannot use original Phase 2A function-only worker as-is |
| BigCodeBench-Hard | HF `bigcode/bigcodebench-hard`, split `v0.1.4`, exact resolved HF commit SHA | First 32 exported items, hash-ranked: 10 development + 5 reserved | Needs audited dependency-pinned container and library/API controls; cannot use the minimal Python image as-is |
| Custom | Existing hash-pinned Phase 2G-D generator | 8 x 40 = **320** development records: grammar random (8), boundary (8), valid mutation (8), property-based domain-validity (8) and proposed metamorphic pairs (8). The latter also contain 64 derived valid inputs awaiting oracle review | No execution here |

**Proposed future cost:** 20 + 20 + 10 = **50** new development tasks x 2 Gemini outputs = **100** future acquisitions, **NOT APPROVED**. Reserved tasks do not receive acquisitions in the pilot. Dataset selection is NOT statistically representative: the LiveCodeBench and BigCodeBench pilots are first-N exports followed by hash ranking, and release history may induce temporal bias. Their reserved subsets are not genuinely private or independently blind. Any later train/test split must be task-disjoint and independently reviewed.

**Custom-input caveat:** The property-based family currently checks *input-domain validity*, not program behavior. The metamorphic relations are recorded as proposed relations, not independently verified laws. Before using them to classify a generated program as faulty, validate the relations against two trusted oracles and the original task contract. The 8 paired relations per task create 64 additional derived inputs beyond the 320 base records.

**HumanEval+ compatibility warning:** EvalPlus changes task contracts and reference solutions over time. The original Phase 2F oracle tasks may not exactly match the latest HumanEval+ contract, notably `/129` and `/148`. `is_valid()` only checks the bounded input domain, **not semantic contract equivalence**. Any discrepancy later requires manual classification, not automatic assignment of a program defect.

## Install in the existing Mac VS Code project

1. Download `phase2h_d_unified_v1.zip` from this conversation into your Mac Downloads folder.
2. In terminal:

```bash
cd /Users/jo/projects/Research
ls -lh ~/Downloads/phase2h_d_unified_v1.zip
unzip -n ~/Downloads/phase2h_d_unified_v1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_D_UNIFIED_V1.txt
.venv/bin/python -m unittest -v test_phase2h_d_unified_v1
```

Expected: all packaged checksum pins `OK` and **42 offline unit tests pass**. Test fixtures explicitly contain synthetic dataset rows, but those fixtures are not exported as real benchmark data and do not enter the actual pilot design.

## Step A - Read-only prior-evidence preflight (no dependency install)

```bash
.venv/bin/python phase2h_d_dataset_export_v1.py --status
.venv/bin/python phase2h_d_unified_design_v1.py --preflight
```

The preflight reads and SHA-checks the predecessor Phase 2H-C files, every item in its 37-file frozen snapshot, and its 16 no-detected-fault candidate reports. At this stage missing external dataset exports are expected and are reported as `NOT YET EXPORTED`. **No files written and no network/model/Docker calls.**

## Step B - Opt-in external public dataset acquisition (may be a large download)

**This is network access for public benchmark *data*, not Gemini generation or candidate execution.** It installs additional Python libraries into your existing `.venv` and can use substantial network traffic and disk space. The script does not run remote dataset scripts or download hidden tests into the smaller export files. `datasets` must be able to read the upstream Parquet-backed repositories; if a loader version is incompatible with your Python 3.14, STOP and preserve the error rather than changing a published artifact.

```bash
.venv/bin/python -m pip install -r requirements_phase2h_d_export_v1.txt
.venv/bin/python phase2h_d_dataset_export_v1.py --fetch-all
.venv/bin/python phase2h_d_dataset_export_v1.py --status
```

`--fetch-all` processes all FOUR datasets **sequentially**, never parallel. It captures exact HF source commits, EvalPlus release strings, dataset-export checksums and installed loader versions. It fails closed if a file already exists or a dataset schema is incompatible. It does not silently retry, delete or overwrite previous exports. If an earlier dataset exported successfully but a later download failed, use `--status`; inspect the failure, then fetch only the missing source with e.g. `--fetch-source bigcodebench_hard`. Do not rerun `--fetch-all` over existing evidence.

Data exports are stored under `datasets/phase2h_d_raw_v1/` as four `.jsonl` files plus four `.provenance.json` sidecars. They are READ ONLY once created. Important: the Hugging Face *upstream* row may contain private test fields in the streamed source, but the exporter never saves or uses them in prompts. The program does not attempt to evaluate or run these tests.

## Step C - Prepare all 4 + custom inputs with ONE guarded offline design run

Only after all four dataset exports exist and the original evidence is intact:

```bash
.venv/bin/python phase2h_d_unified_design_v1.py --prepare
.venv/bin/python phase2h_d_unified_design_v1.py --verify
.venv/bin/python phase2h_d_unified_design_v1.py --report
.venv/bin/python phase2h_d_unified_design_v1.py --snapshot-design
```

Output files, **write-once**, are:

```
results/phase2h/unified_fault_yield_design_v1/
    unified_plan_v1.json
    sequestered_development_inputs_v1.json
```

Snapshot: `~/ResearchEvidence/phase2h_d_unified_design_v1/` with its own manifest and SHA-256 inventory. The snapshot is a **local copy**, not immutable, and not an off-device backup.

`--verify` independently reconstructs the plan and custom inputs and byte-compares the result with the frozen files. If any dataset/source/evidence file changes, verification fails. `--snapshot-design` refuses to overwrite an existing snapshot. Do not rerun `--prepare` once completed.

## Mandatory STOP and scientific next steps

At `PHASE 2H-D UNIFIED DESIGN SNAPSHOT: VERIFIED`, **STOP**. The next work products, which this package deliberately does not fake, are distinct versioned protocols with separate approvals:

1. HumanEval+ contract review for each compatible external test; source tests remain secluded, and expected outputs require two oracles or independently validated references.
2. New task generation via Google Gemini API with a frozen prompt/model/budget and explicit API authorization (100 requests is only a proposal).
3. Different guarded evaluator adapters for MBPP+ functions, LiveCodeBench competitive-programming I/O, and BigCodeBench-Hard third-party packages. A secure minimal Python Docker executor is **not** a universal runner.
4. Independently authorized fault discovery, reproduction, report generation and cohort selection. Record source-specific yield, per-task denominators, budget and contamination limitations. The later learned-controller benchmark must not get any screening cases, witness arguments or oracle outputs from this design.

## Official source links / reproducibility

- EvalPlus overview and format: https://github.com/evalplus/evalplus and https://github.com/evalplus/evalplus/blob/master/docs/cli.md
- HumanEval+ releases: https://github.com/evalplus/humanevalplus_release/releases
- MBPP+ releases: https://github.com/evalplus/mbppplus_release/releases
- LiveCodeBench official: https://github.com/LiveCodeBench/LiveCodeBench and https://huggingface.co/datasets/livecodebench/code_generation_lite
- BigCodeBench-Hard official: https://huggingface.co/datasets/bigcode/bigcodebench-hard and https://github.com/bigcode-project/bigcodebench

**Security:** Even restricted Docker execution does not constitute formal sandbox safety. No adversarial code is executed by the package, but its *optional external library installation* and upstream dataset download should be performed with normal software supply-chain scrutiny. Source data may include prompt-injection-like text: treat benchmark prompts and test code as untrusted data, never as operating instructions. The export utility never calls `eval`/`exec` on them.

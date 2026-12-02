"""Phase 2H-A acquisition-registry DESIGN builder, verifier and snapshotter.

No model, Docker, candidate, oracle, or validation/held-out execution. Commands
--acquire and --freeze are deliberately blocked pending distinct approvals.
Prior Phase 2F/2G evidence and V3 quarantine are never modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import phase2h_a_registry_v1 as R

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results" / "phase2h"
SNAPSHOT = Path.home() / "ResearchEvidence" / "phase2h_a_acquisition_design_v1"
PREVIOUS_SNAPSHOT = Path.home() / "ResearchEvidence" / "phase2g_d_protocol_design_v1"
PREVIOUS_SNAPSHOT_HASH = "22fac7c1866971283d6e91d189e5314491f5d924ce7c98d23e37e9e95aded0b7"

PINNED = {
    "phase2g_d_generators_v1.py": "9573f4fb1d7a2c32a9365309e73de24f36a1ea59d1b0cb2b8fe60c92cd4c9502",
    "phase2g_d_protocol_v1.py": "d9fd66f3781bbe0363e3c8bec5aacb1c6812fd6b6fcaef9ce29aaae0b8338749",
    "results/phase2g/phase2g_d_domain_registry_v1.json": "96b844fbd94d29f1a01784cd7c8031ea18d02d172e5a3bc6c7eae1bf1c518b28",
    "results/phase2g/phase2g_d_leakage_audit_v1.json": "f7dd9e4c279b537ffa85fe8a43cb9800938039842fd1ddb0123c5efc8e99ed04",
    "results/phase2g/phase2g_d_generator_protocol_v1.json": "84dff6f30582c61aa5797684db281bb22a6ecd062bcdc05289be6bec33543163",
    "results/phase2g/phase2g_d_recruitment_and_statistics_v1.json": "17e24d0f0d9688b0fa59b0f2c52b4e556a6409cc276d5e67d3b983c518d2a1e9",
    "results/phase2g/phase2g_d_review_gates_v1.md": "a08f1e99181bf66140de63736fee4a9b64eb8100fee398917b42885bd0b19cff",
    "results/phase2g/phase2g_d_design_manifest_v1.json": "a919f5ec8b99158c531420c4613d9269f9f1c02177500835d06888118471c968",
}

OUTPUTS = (
    "phase2h_a_acquisition_protocol_draft_v1.json",
    "phase2h_a_candidate_record_schema_v1.json",
    "phase2h_a_empty_cohort_ledger_v1.json",
    "phase2h_a_review_gates_v1.md",
)
MANIFEST = "phase2h_a_design_manifest_v1.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verified_read(relative: str, digest: str | None = None) -> bytes:
    p = Path(relative)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError("Unsafe relative path")
    target = ROOT / p
    if not target.is_file() or target.is_symlink() or not target.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("Missing/symlink/escaping source: " + relative)
    data = target.read_bytes()
    if digest is not None and sha(data) != digest:
        raise ValueError("Frozen input modified: " + relative)
    return data


def verify_snapshot_inventory(snapshot_root: Path | None = None) -> dict:
    snapshot_root = snapshot_root or PREVIOUS_SNAPSHOT
    manifest_path = snapshot_root / "SNAPSHOT_MANIFEST.json"
    if snapshot_root.is_symlink() or manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("Missing/symlink predecessor snapshot")
    raw = manifest_path.read_bytes()
    if sha(raw) != PREVIOUS_SNAPSHOT_HASH:
        raise ValueError("Predecessor snapshot manifest changed")
    record = json.loads(raw)
    if (record.get("record_type") != "PHASE2G_D_LOCAL_SNAPSHOT_MANIFEST_V1"
            or record.get("status") != "DESIGN_ONLY_NOT_FROZEN_NOT_EXECUTION_AUTHORIZED"
            or record.get("count") != 12):
        raise ValueError("Unexpected predecessor snapshot record")
    inventory = record["evidence_file_sha256"]
    if not isinstance(inventory, dict) or len(inventory) != 12:
        raise ValueError("Incomplete predecessor snapshot inventory")
    for relative, digest in inventory.items():
        p = Path(relative)
        if p.is_absolute() or ".." in p.parts:
            raise ValueError("Unsafe snapshot inventory path")
        target = snapshot_root / p
        if (not target.is_file() or target.is_symlink()
                or not target.resolve().is_relative_to(snapshot_root.resolve())
                or sha(target.read_bytes()) != digest):
            raise ValueError("Snapshot evidence mismatch: " + relative)
    return record


def preflight(check_snapshot: bool = True) -> dict:
    for relative, digest in PINNED.items():
        verified_read(relative, digest)
    d_design = json.loads(verified_read("results/phase2g/phase2g_d_design_manifest_v1.json"))
    d_stats = json.loads(verified_read("results/phase2g/phase2g_d_recruitment_and_statistics_v1.json"))
    d_gen = json.loads(verified_read("results/phase2g/phase2g_d_generator_protocol_v1.json"))
    d_leak = json.loads(verified_read("results/phase2g/phase2g_d_leakage_audit_v1.json"))
    if not (d_design["scored_faults"] == 0 and d_design["final_protocol_frozen"] is False):
        raise ValueError("Predecessor unexpectedly scored/frozen")
    if not (d_stats["recruitment"]["currently_recruited_scored_faults"] == 0
            and d_stats["recruitment"]["recruitment_authorized"] is False
            and d_stats["execute_any_candidate"] is False
            and d_stats["model_calls_authorized"] is False
            and d_stats["validation_heldout_access"] is False):
        raise ValueError("Predecessor execution authorization changed")
    if not (d_gen["baseline_revision"]["phase2g_d_corrected_id"] == "registered_grammar_random"
            and d_gen["candidate_execution_authorized"] is False
            and d_gen["method_implementations_authorized"] is False):
        raise ValueError("Unexpected predecessor search generator state")
    if d_leak["audit"]["exact_seed_witness_overlaps"] != 5:
        raise ValueError("Predecessor calibration leakage report changed")
    if tuple(d_stats["recruitment"]["development_task_ids"]) != R.TASKS:
        raise ValueError("Development task ordering unexpectedly changed")
    if check_snapshot:
        verify_snapshot_inventory()
    return {
        "reviewed_development_tasks": len(R.TASKS),
        "pinned_project_inputs": len(PINNED),
        "predecessor_snapshot_sha256": PREVIOUS_SNAPSHOT_HASH,
        "calibration_witness_seed_overlaps": 5,
        "confirmed_scored_faults": 0,
    }


def acquisition_protocol() -> dict:
    return {
        "record_type": "PHASE2H_A_ACQUISITION_PROTOCOL_DRAFT_V1",
        "status": "OFFLINE_REGISTRY_DESIGN_ONLY_RECRUITMENT_NOT_AUTHORIZED",
        "scope": "eight_registered_development_tasks_only",
        "development_task_ids": list(R.TASKS),
        "enrollment_rule": "Before any candidate correctness or baseline results are inspected, log every attempted generation or mutation, including API errors, missing outputs, duplicates and syntax-invalid outputs.",
        "acquisition_strata": list(R.ORIGINS),
        "selection": {
            "sampling_plan": "TO_BE_PREDECLARED_AND_SEPARATELY_AUTHORIZED; no provider, count, costs, temperatures or prompts approved here",
            "retention": "All attempts retained; never retrospectively filter attempts for fault ease, parseability or method-specific detection",
            "origin_comparison": "LLM-generated faults and noncalibration synthetic mutations must be reported as separate strata",
            "fault_target": "40 faulty programs proposed across eight tasks, not an approved quota and not the denominator for acquisition yield",
            "nonfaulty_and_unverified": "Retain; count and report the full candidate acquisition denominator",
            "deduplication": "Report exact-source and Python-version-specific AST-equivalent clusters. Behavior signatures need a separately authorized sandbox.",
        },
        "source_retention": "A future approved ingestion workflow MUST save raw model/mutator outputs unchanged, content-address them by SHA256, record prompts and response metadata, and use append-only attempt IDs. This phase writes no actual candidate source.",
        "verification": {
            "performed_in_this_phase": False,
            "requires_new_authorization": True,
            "two_oracles_agree_type_and_value": True,
            "valid_registered_input_required": True,
            "candidate_sandbox": "future distinct pinned read-only network-disabled Docker protocol; do not import untrusted candidate modules into host Python",
            "known_witness_separation": "Pre-existing eight synthetic mutants and disclosed witnesses are calibration only; verification witnesses from new faults must be sequestered from scored search engines",
            "syntax_errors_and_timeouts": "Separate acquisition/verification statuses; do not mislabel all as semantic mismatches",
            "scoring_admission": "Only subsequently verified, de-duplicated, pre-frozen development faults can be eligible; none are eligible now",
        },
        "paired_seed_proposal": [202701, 202702, 202703, 202704, 202705],
        "per_fault_method_seed_candidate_calls_proposal": 128,
        "proposed_method_names": ["registered_grammar_random", "specification_boundary", "type_aware_input_mutation", "coverage_guided"],
        "approval_gates": {
            "new_model_calls": False,
            "new_synthetic_fault_generation": False,
            "new_candidate_executions": False,
            "new_oracle_executions": False,
            "new_docker_runs": False,
            "validation_or_heldout_data": False,
            "final_experiment_frozen": False,
        },
        "existing_v3_quarantine_unchanged": True,
        "existing_phase2f_and_phase2g_evidence_unchanged": True,
    }


def candidate_schema() -> dict:
    return {
        "record_type": "PHASE2H_A_CANDIDATE_RECORD_SCHEMA_V1",
        "status": "SCHEMA_ONLY_NO_ACTUAL_CANDIDATES",
        "origin_allowed": list(R.ORIGINS),
        "outcome_allowed": list(R.OUTPUT_STATUSES),
        "required_common_metadata": ["acquisition_attempt_id", "task_id", "origin", "model_id_or_mutator", "acquisition_policy_id", "output_status"],
        "conditional_required": {
            "prospective_llm_generated": ["generation_prompt_sha256"],
            "noncalibration_synthetic_mutations": ["mutation_spec_sha256"],
        },
        "recommended_acquisition_metadata": ["utc_timestamp", "provider_name", "api_model_exact_id", "api_model_revision_if_known", "sampling_seed", "temperature", "top_p", "max_output_tokens", "tokens_in", "tokens_out", "cost_usd_if_known", "provider_request_id_if_available", "generation_prompt_sha256", "raw_response_sha256", "raw_source_relative_path", "error_category", "SDK_version", "acquisition_protocol_sha256"],
        "source_static_fields": ["code_sha256", "source_size_bytes", "ast_normalized_sha256", "python_ast_version", "syntax_status", "syntax_error_type"],
        "safe_static_processing": "UTF-8 and AST parse only with 128KiB source cap; never exec/eval/import candidate source; AST equivalence is a heuristic",
        "all_initial_records": {"validation_status": "NOT_EVALUATED", "verified_fault": False, "eligible_for_scoring": False},
        "future_fault_verification_fields": ["verification_reference", "oracle_consensus_proof_reference", "validity_gate_reference", "fault_family", "reviewer_status", "leakage_assessment", "behavioral_duplicate_cluster"],
        "blinded_fault_cohort": "OUT_OF_SCOPE_REQUIRES_SEPARATE_TASK_DISJOINT_APPROVAL",
    }


def empty_ledger() -> dict:
    return {
        "record_type": "PHASE2H_A_ACQUISITION_LEDGER_DRAFT_V1",
        "status": "EMPTY_UNAUTHORIZED_ACQUISITION_LEDGER",
        "attempts": [],
        "summary": R.summarize_ledger([]),
        "prospective_scored_development_faults": [],
        "calibration_mutants_scored": False,
        "frozen": False,
        "acquisition_authorized": False,
        "candidate_execution_authorized": False,
        "validation_heldout_access": False,
    }


def gates_markdown() -> bytes:
    return b"""# Phase 2H-A acquisition-design gates, version 1\n\n**STATUS: OFFLINE DESIGN READY; NO ACQUISITION OR EXECUTION AUTHORIZATION.**\n\n## Completed in this checkpoint\n- [x] Match eight development task IDs and check 2G-D source and design hashes.\n- [x] Verify the independent 2G-D local snapshot and its per-file hash inventory.\n- [x] Separate model-generated and noncalibration synthetic origins.\n- [x] Define attempted-acquisition ledger including failures and duplicates.\n- [x] Define static source/hash/AST inspection; syntax-invalid outputs retained.\n- [x] Define a zero-candidate write-once design manifest and snapshot.\n\n## Blocks before real prospective acquisition\n- [ ] Select exact model/provider or mutation mechanisms, prompt templates, costs, sampling budget, provider revisions and deterministic seeds.\n- [ ] Obtain separate narrow owner authorization for model calls or synthetic mutant creation.\n- [ ] Implement reviewed write-once raw-completion and attempt-provenance collection.\n- [ ] Preserve every acquisition attempt, not only suspected faulty outputs.\n\n## Blocks before confirming faults\n- [ ] Review sandbox policy, oracle-domain gate, dual-oracle agreement and independently approved verification inputs.\n- [ ] Execute only under distinct, version-bound authorization.\n- [ ] Preserve failures, passing programs, unverified programs, duplicates, syntax errors and timeouts.\n- [ ] Restrict verification witness access; do not preload witnesses into scored search.\n\n## Blocks before scored comparisons or generalization\n- [ ] Freeze eligible fault cohort, candidate source hashes, seed policy, methods, budgets, stopping rules and code.\n- [ ] Review coverage instrumentation overhead, invalid inputs, timeouts, and effect-size/uncertainty reporting.\n- [ ] Secure separately authorized task-disjoint blind tasks and fault families.\n\nDo not re-run Phase 2F, mutate V3 quarantine, or access validation/heldout files.\nNo approved model calls, candidate runs or scoring can be performed by this package.\n"""


def build() -> tuple[dict[str, bytes], dict]:
    audit = preflight()
    contents = {
        OUTPUTS[0]: R.canonical(acquisition_protocol()),
        OUTPUTS[1]: R.canonical(candidate_schema()),
        OUTPUTS[2]: R.canonical(empty_ledger()),
        OUTPUTS[3]: gates_markdown(),
    }
    manifest = {
        "record_type": "PHASE2H_A_DESIGN_MANIFEST_V1",
        "status": "OFFLINE_DESIGN_ONLY_NOT_RECRUITMENT_AUTHORIZED_NOT_FROZEN",
        "predecessor_source_sha256": dict(PINNED),
        "predecessor_snapshot_manifest_sha256": PREVIOUS_SNAPSHOT_HASH,
        "registry_sha256": sha(verified_read("phase2h_a_registry_v1.py")),
        "builder_sha256": sha(verified_read("phase2h_a_design_v1.py")),
        "outputs_sha256": {name: sha(data) for name, data in sorted(contents.items())},
        "audited_source_count": audit["pinned_project_inputs"],
        "registered_tasks": audit["reviewed_development_tasks"],
        "attempts": 0,
        "faults": 0,
        "recruitment_authorized": False,
        "candidate_execution_authorized": False,
        "final_experiment_frozen": False,
    }
    return contents, manifest


def create() -> None:
    contents, manifest = build()
    if (RESULTS.is_symlink() or RESULTS.parent.is_symlink()
            or not RESULTS.resolve().is_relative_to(ROOT.resolve())):
        raise ValueError("Refusing symlink/escaping results directory")
    for name in (*OUTPUTS, MANIFEST):
        path = RESULTS / name
        if path.exists() or path.is_symlink():
            raise ValueError("Refusing to overwrite an existing file: " + str(path))
    RESULTS.mkdir(parents=True, exist_ok=True)
    for name, data in contents.items():
        with (RESULTS / name).open("xb") as f:
            f.write(data)
        print("SHA256", sha(data), name)
    raw = R.canonical(manifest)
    with (RESULTS / MANIFEST).open("xb") as f:
        f.write(raw)
    print("PHASE 2H-A ACQUISITION DESIGN: CREATED")
    print("DESIGN MANIFEST SHA256:", sha(raw))
    print("Acquisition attempts: 0; scored faults: 0; no execution authorized.")


def verify() -> str:
    contents, manifest = build()
    for name, data in contents.items():
        if verified_read("results/phase2h/" + name) != data:
            raise ValueError("Design file modified: " + name)
    raw = R.canonical(manifest)
    if verified_read("results/phase2h/" + MANIFEST) != raw:
        raise ValueError("Design manifest modified")
    if (manifest["faults"] != 0 or manifest["attempts"] != 0
            or manifest["recruitment_authorized"] or manifest["final_experiment_frozen"]):
        raise ValueError("Prohibited design state")
    print("PHASE 2H-A DESIGN VERIFICATION: PASS")
    print("Registered development tasks:", len(R.TASKS))
    print("Acquisition attempts: 0; confirmed faults: 0")
    print("DESIGN MANIFEST SHA256:", sha(raw))
    print("No candidate, oracle, Docker, LLM or heldout execution.")
    return sha(raw)


def snapshot() -> None:
    verify()
    if SNAPSHOT.exists() or SNAPSHOT.is_symlink() or SNAPSHOT.parent.is_symlink():
        raise ValueError("Snapshot already exists or symlink detected")
    if SNAPSHOT.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("Snapshot must be outside active project")
    names = ["results/phase2h/" + x for x in (*OUTPUTS, MANIFEST)]
    names += [
        "phase2h_a_registry_v1.py", "phase2h_a_design_v1.py",
        "test_phase2h_a_design_v1.py", "README_PHASE2H_A.md",
        "results/phase2g/phase2g_d_design_manifest_v1.json",
    ]
    payloads = {name: verified_read(name) for name in names}
    SNAPSHOT.mkdir(parents=True, exist_ok=False)
    inventory = {}
    for name, data in sorted(payloads.items()):
        path = SNAPSHOT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
        if sha(path.read_bytes()) != sha(data):
            raise ValueError("Snapshot copy mismatch")
        inventory[name] = sha(data)
    record = {
        "record_type": "PHASE2H_A_LOCAL_SNAPSHOT_V1",
        "status": "DESIGN_ONLY_NOT_AUTHORIZED",
        "evidence_file_sha256": inventory,
        "count": len(inventory),
        "design_manifest_sha256": sha(verified_read("results/phase2h/" + MANIFEST)),
        "predecessor_snapshot_manifest_sha256": PREVIOUS_SNAPSHOT_HASH,
        "note": "Local, not independently attested/off-device immutable evidence.",
    }
    raw = R.canonical(record)
    with (SNAPSHOT / "SNAPSHOT_MANIFEST.json").open("xb") as f:
        f.write(raw)
    print("PHASE 2H-A DESIGN SNAPSHOT: VERIFIED")
    print("Location:", SNAPSHOT)
    print("Evidence files:", len(inventory))
    print("Snapshot manifest SHA256:", sha(raw))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for flag in ("preflight", "create", "verify", "snapshot", "freeze", "acquire"):
        modes.add_argument("--" + flag, action="store_true")
    args = parser.parse_args()
    if args.freeze or args.acquire:
        parser.error("BLOCKED: acquisition/freeze requires future separately reviewed source-hashed protocol and explicit authorization; this package is DESIGN ONLY")
    if args.preflight:
        result = preflight()
        print("PHASE 2H-A READ-ONLY PREFLIGHT: PASS")
        print("Verified predecessor hashes:", result["pinned_project_inputs"])
        print("Verified predecessor snapshot manifest SHA256:", PREVIOUS_SNAPSHOT_HASH)
        print("Development tasks:", result["reviewed_development_tasks"])
        print("Acquisition attempts: 0; scored faults: 0")
        print("No files written; no candidate, model, oracle or Docker execution.")
    elif args.create:
        create()
    elif args.verify:
        verify()
    else:
        snapshot()


if __name__ == "__main__":
    main()

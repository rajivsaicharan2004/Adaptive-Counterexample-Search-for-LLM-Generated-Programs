"""Phase 2G-D design-only provenance, leakage, generator, and protocol builder.

Commands: --preflight (read-only), --create (new versioned draft files),
--verify (read-only), --snapshot (new local snapshot), --freeze (blocked).

No candidate programs, oracle functions, LLM clients, Docker, or evaluation
partitions are loaded or executed. This does NOT authorize a search study.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path

import phase2g_d_generators_v1 as G

ROOT = Path(__file__).resolve().parent
RESULT_DIR = ROOT / "results" / "phase2g"
SNAPSHOT_DIR = Path.home() / "ResearchEvidence" / "phase2g_d_protocol_design_v1"

# Independently established hashes from completed Phases 2F, 2G and 2G-C.
# Never modify prior artifacts as part of this workflow.
PINNED = {
    "phase2f_oracles_v1.py": "40eb9647e85d514442868de8fcf9da5c5a96e9b56d78aeb652a424fad07b7833",
    "phase2f_mutant_calibration_v1.py": "d49946a684616e1ed7208fac37a1de3876e6991abaf5aaf634a1a9a51bc5cd70",
    "results/phase2g/phase2g_oracle_fault_registry_draft_v1.json": "ed06b009d6d294d76fb4d268ade36b785fe6fedb65ccc04fa2dfb9c8114303a3",
    "results/phase2g/phase2g_oracle_review_checklist_v1.md": "5ba313d2b04e50321af092278cae373106cbcb815417f8d4c871aac1c8b6d6ba",
    "results/phase2g/phase2g_mutant_witness_review_draft_v1.json": "269d7e3a9641806ef9cd43b44e777eccb8643187ffcc6d6aa3a734505e12ec3a",
    "results/phase2g/phase2g_witness_validation_protocol_draft_v1.json": "fda98b3f46d7b18dbdd267635ce3c4be59afebb5c47c008add3ae304aafa1768",
    "results/phase2g/phase2g_witness_validation_authorization_v1.json": "034f24276c3974970a97948f697e5545430a3ad8a0ccfa1a1f2a4b1f7cff2809",
    "results/phase2g/phase2g_witness_validation_v1_report.json": "ef1087d5563cf63e89cee8c802f341ae25ad5ac60abef6d066fb31b1d8586276",
    "results/phase2g/phase2g_c_benchmark_design_draft_v1.json": "5ef0a546b1834974416d6b3cd711b89564d1c76c75453d987e304a187679b3e6",
    "results/phase2g/phase2g_c_fault_cohort_draft_v1.json": "f27cb5384e056140149111c6b19e490019d81e730aefff351fa40053974bba5c",
    "results/phase2g/phase2g_c_budget_draft_v1.json": "133f1721729c3f03a572f85c8711dfc6148b23f8b1092266c283c2942176b0df",
    "results/phase2g/phase2g_c_review_checklist_draft_v1.md": "d8529b26873f79edc6c2455ef21f002dc5fa4024720961ec843e39c29a4d91cd",
    "results/phase2g/phase2g_c_design_manifest_v1.json": "9b6fb27cb78dfbb4a76fc45585cae6bcbf1ac4b6aebe0672a4b42f2818b1b93b",
}
EXPECTED_OVERLAPS = (
    "HumanEval/112", "HumanEval/90", "HumanEval/74", "HumanEval/148", "HumanEval/150"
)
SEEDS = (202701, 202702, 202703, 202704, 202705)
OUTPUT_NAMES = (
    "phase2g_d_domain_registry_v1.json",
    "phase2g_d_leakage_audit_v1.json",
    "phase2g_d_generator_protocol_v1.json",
    "phase2g_d_recruitment_and_statistics_v1.json",
    "phase2g_d_review_gates_v1.md",
)
MANIFEST_NAME = "phase2g_d_design_manifest_v1.json"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(obj: dict) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("utf-8")


def verified_read(relative: str, expected: str | None = None) -> bytes:
    p = Path(relative)
    assert not p.is_absolute() and ".." not in p.parts, f"Bad relative path: {relative}"
    path = ROOT / p
    assert path.is_file() and not path.is_symlink(), f"Missing/non-regular source: {relative}"
    assert path.resolve().is_relative_to(ROOT), f"Escaping source root: {relative}"
    data = path.read_bytes()
    if expected is not None:
        assert sha(data) == expected, f"Frozen SHA-256 changed: {relative}"
    return data


def static_source_audit(oracle_source: str, witness_record: dict) -> dict:
    """AST inspection ONLY. Never import or invoke the prior oracle module."""
    tree = ast.parse(oracle_source)
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert {"check_args", "random_case", "seed_cases"}.issubset(functions)

    # The source's ALPHABET must equal the exact reviewed expression.
    alpha = None
    planets = None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "ALPHABET":
                    alpha = ast.get_source_segment(oracle_source, node)
                if isinstance(target, ast.Name) and target.id == "PLANETS":
                    planets = ast.literal_eval(node.value)
    assert alpha is not None and alpha.strip() == (
        'ALPHABET = string.ascii_letters + string.digits + " .,!?_-:;"'
    )
    assert planets == G.PLANETS

    seed_return = [n for n in functions["seed_cases"].body if isinstance(n, ast.Return)]
    assert len(seed_return) == 1
    selection = seed_return[0].value
    assert isinstance(selection, ast.Subscript) and isinstance(selection.value, ast.Dict)
    seeds = ast.literal_eval(selection.value)
    assert set(seeds) == set(G.TASKS)
    assert all(isinstance(v, list) for v in seeds.values())

    witness_list = witness_record["witnesses"]
    assert len(witness_list) == 8
    assert {w["task_id"] for w in witness_list} == set(G.TASKS)
    overlap = sorted(w["task_id"] for w in witness_list if w["args"] in seeds[w["task_id"]])
    assert overlap == sorted(EXPECTED_OVERLAPS), f"Seed overlap changed: {overlap}"

    # This check establishes only the 5 EXACT recorded overlaps; more widely
    # known cases and semantic analogues may also be present.
    return {
        "reviewed_alphabet_literal": 'string.ascii_letters + string.digits + " .,!?_-:;"',
        "reviewed_alphabet_size": len(G.ALPHABET),
        "planet_order": list(planets),
        "seeded_tasks": len(seeds),
        "witnesses": len(witness_list),
        "exact_seed_witness_overlaps": len(overlap),
        "overlap_task_ids": overlap,
        "nonoverlap_task_ids": sorted(set(G.TASKS) - set(overlap)),
        "interpretation": "Known public calibration inputs were present in development seed_cases. This does not imply all other seed cases are novel.",
    }


def preflight() -> dict:
    for path, expected in PINNED.items():
        verified_read(path, expected)
    assert G.ALPHABET == __import__("string").ascii_letters + __import__("string").digits + " .,!?_-:;"
    assert len(G.TASKS) == 8
    assert len(G.BOUNDARY_CATEGORIES) == 8
    assert all(len(G.BOUNDARY_CATEGORIES[t]) == 3 for t in G.TASKS)

    witness = json.loads(verified_read("results/phase2g/phase2g_mutant_witness_review_draft_v1.json"))
    existing_report = json.loads(verified_read("results/phase2g/phase2g_witness_validation_v1_report.json"))
    assert existing_report["status"] == "PASS"
    assert existing_report["witnesses_verified"] == 8
    assert len(existing_report["outcomes"]) == 8
    assert all(outcome["pass"] for outcome in existing_report["outcomes"])

    old_design = json.loads(verified_read("results/phase2g/phase2g_c_benchmark_design_draft_v1.json"))
    old_cohort = json.loads(verified_read("results/phase2g/phase2g_c_fault_cohort_draft_v1.json"))
    old_budget = json.loads(verified_read("results/phase2g/phase2g_c_budget_draft_v1.json"))
    assert old_design["status"] == "DRAFT_DESIGN_ONLY_NOT_EXECUTION_AUTHORIZED"
    assert old_design["population"]["scored_faults_current"] == 0
    assert tuple(old_design["sampling"]["paired_seeds"]) == SEEDS
    assert old_cohort["scored_development_faults"] == []
    assert old_cohort["scored_blind_faults"] == []
    assert old_cohort["recruitment_authorized"] is False
    assert old_budget["hypothetical_total_candidate_calls"] == 102400
    assert old_budget["per_fault_method_seed_calls"] == 128

    audit = static_source_audit(
        verified_read("phase2f_oracles_v1.py").decode("utf-8"), witness
    )
    return audit


def domain_registry() -> dict:
    return {
        "record_type": "PHASE2G_D_DOMAIN_REGISTRY_V1",
        "status": "DESIGN_ONLY_REGISTERED_DEVELOPMENT_DOMAINS",
        "source_sha256": PINNED["phase2f_oracles_v1.py"],
        "generator_source_sha256": sha(verified_read("phase2g_d_generators_v1.py")),
        "alphabet": G.ALPHABET,
        "alphabet_length": len(G.ALPHABET),
        "planets": list(G.PLANETS),
        "domains": {
            "HumanEval/129": "args=[grid,k], square N=2..4, exact permutation 1..N^2, integer k=1..8; revisits allowed",
            "HumanEval/69": "args=[list], 1..60 true ints each 1..100",
            "HumanEval/112": "args=[s,c], each 0..80 chars drawn from ALPHABET",
            "HumanEval/90": "args=[list], 0..80 true ints each -100..100",
            "HumanEval/111": "args=[s], empty or 1..80 lowercase one-character tokens joined by exactly one ASCII space",
            "HumanEval/74": "args=[list1,list2], each list 0..20 strings, strings 0..40 chars from ALPHABET",
            "HumanEval/148": "args=[name1,name2], any Python strings of length <=30; invalid names permitted, including Unicode",
            "HumanEval/150": "args=[n,x,y], true ints, n 0..10000, x/y -1000..1000; bool excluded",
        },
        "domain_check": "phase2g_d_generators_v1.is_valid is a pure mirror of Phase 2F registered check_args; Phase 2F source unchanged",
        "original_task_domains": "These are bounded development domains, not the full official HumanEval task domains.",
        "validation_and_heldout_access": False,
    }


def generator_protocol() -> dict:
    per_task = {
        "HumanEval/129": "N discrete-uniform 2..4; shuffle permutation uniformly conditional on N; k discrete-uniform 1..8",
        "HumanEval/69": "length discrete-uniform 1..60; each element independent discrete-uniform 1..100",
        "HumanEval/112": "s,c lengths independent discrete-uniform 0..80; each character iid uniform from recorded 71-symbol ALPHABET",
        "HumanEval/90": "length discrete-uniform 0..80; each value iid discrete-uniform -100..100",
        "HumanEval/111": "token-count discrete-uniform 0..80; each token iid uniform over 26 lowercase ASCII characters; zero tokens -> empty string",
        "HumanEval/74": "two list lengths independent discrete-uniform 0..20; string lengths iid 0..40; symbols iid uniform over ALPHABET",
        "HumanEval/148": "each endpoint iid uniform over 8 recognized planets plus 4 canonical invalid strings; finite support subset, NOT uniform over full accepted strings",
        "HumanEval/150": "n discrete-uniform 0..10000; x and y independently discrete-uniform -1000..1000",
    }
    return {
        "record_type": "PHASE2G_D_GENERATOR_PROTOCOL_V1",
        "status": "DRAFT_TESTED_PURE_GENERATORS_NOT_SEARCH_EXECUTION_AUTHORIZED",
        "generator_module": "phase2g_d_generators_v1.py",
        "generator_sha256": sha(verified_read("phase2g_d_generators_v1.py")),
        "generator_functions": ["reference_random", "boundary_case", "mutate_valid", "is_valid", "boundary_property"],
        "baseline_revision": {
            "phase2g_c_draft_id": "uniform_domain_random",
            "phase2g_d_corrected_id": "registered_grammar_random",
            "reason": "Uniform per declared grammar decision does not yield uniform probability over the entire variable-sized valid-input domain.",
            "replaces_old_draft": False,
        },
        "methods_proposed": ["registered_grammar_random", "specification_boundary", "type_aware_input_mutation", "coverage_guided"],
        "reference_random_hierarchical_distributions": per_task,
        "boundary_categories": {t: list(G.BOUNDARY_CATEGORIES[t]) for t in G.TASKS},
        "boundary_policy": "Categories derive only from public specifications. No seed_cases or calibration witness records are imported by generator module. Validate category invariants before labeling.",
        "mutation_policy": "Input-type-aware operations preserve registered input validity. Duplicates are counted and logged; future search runner controls seed pools.",
        "coverage_policy": "Requires separately approved Docker-only candidate instrumentation. No coverage code or candidate execution in Phase 2G-D.",
        "input_validity": "Validate every proposal before a future candidate call; failed proposals use proposal budget but not candidate-call budget; report both.",
        "accidental_witness_collision": "Do not inject or preload known witnesses. A naturally sampled identical input is valid; log collision for transparency without selectively discarding successful cases.",
        "fairness": "Paired seeds, same task/fault cohort and candidate-invocation limits; record proposal count, oracle calls, instrumentation, elapsed time, and CPU separately.",
        "method_implementations_authorized": False,
        "candidate_execution_authorized": False,
    }


def recruitment_statistics() -> dict:
    return {
        "record_type": "PHASE2G_D_RECRUITMENT_STATISTICS_PROTOCOL_V1",
        "status": "DRAFT_WITH_UNRESOLVED_RECRUITMENT_AND_BLIND_EVALUATION_GATES",
        "recruitment": {
            "development_task_ids": list(G.TASKS),
            "proposed_target_faults": 40,
            "proposed_minimum_per_task": 5,
            "currently_recruited_scored_faults": 0,
            "origins": ["prospective_llm_generated", "noncalibration_synthetic_mutations"],
            "origin_strata_reported_separately": True,
            "enrollment": "Register every acquired program including correct and unverified ones BEFORE baseline performance is viewed; no fault cherry-picking by method results.",
            "fault_confirmation": "Separate approved oracle-agreement validation, with verification evidence and source hash; discovery inputs must not be loaded into scored search methods.",
            "deduplication": ["exact_source_hash", "AST_normalized_hash", "behavior_signature"],
            "provenance_fields": ["fault_id", "task_id", "origin", "model_id_or_mutator", "generation_prompt_sha256", "code_sha256", "acquisition_attempt_id", "duplicate_cluster", "validation_status", "verification_reference", "leakage_assessment"],
            "synthetic_controls": "Existing eight handwritten mutants are calibration-only and excluded from prospective scored cohort.",
            "recruitment_authorized": False,
        },
        "scored_design_proposal": {
            "task_disjoint_evaluation": "Future blind tasks must be different from all eight development tasks; do not access before a separate protocol and approval.",
            "development_only": True,
            "paired_seeds": list(SEEDS),
            "candidate_calls_per_fault_method_seed": 128,
            "methods_count": 4,
            "hypothetical_40_fault_calls_upper_bound": 102400,
            "stop_policy": "Stop after first oracle-verified mismatch, or at 128 candidate calls; keep fixed evaluation cap across all methods.",
            "invalid_input_policy": "Count invalid proposals and repair/rejection attempts separately; no candidate calls for invalid inputs; report valid-input fraction.",
            "timeouts": "Separate label and censoring; do not label every timeout as a semantic mismatch.",
            "oracle_disagreement": "Quarantine ambiguous cases and retain outcome; do not score as verified failure.",
            "budget_boundary": "Candidate calls are a primary experimental axis, not a complete computational-cost equivalence claim.",
            "wallclock_and_cpu": "Report candidate execution time, oracle calls, search overhead, and coverage instrumentation; include cost-aware secondary comparisons.",
        },
        "statistical_analysis": {
            "unit_of_analysis": "Each prospectively acquired faulty program, with five paired random-seed repetitions; models nested within eight development tasks.",
            "primary_estimand": "Mean across enrolled faulty programs of probability that a method detects >=1 verified mismatch within 128 candidate calls, averaging over the five predeclared seeds.",
            "paired_comparison": "Within fault x seed, difference of binary detection indicators vs registered_grammar_random; summarize mean differences and per-task results.",
            "uncertainty": "If enough task clusters, task-level clustered/bootstrap intervals; eight tasks imply unstable cluster inference. Show raw task-level data and sensitivity analyses.",
            "time_to_detection": "Calls-to-first-failure and elapsed seconds, right-censored at caps; prespecified handling of timeouts and invalid proposals.",
            "multiplicity": "Declare primary comparison vs random and label other contrasts exploratory; disclose multiple comparisons.",
            "generalization": "Eight task clusters and development-only sampling cannot support claims of task-disjoint or broad population generalization.",
            "selection_bias": "Report all acquired candidates and fault-confirmation attrition, not just errors with easy witnesses.",
            "seeds_are_not_independent_tasks": True,
        },
        "pending_gates": [
            "Prospectively recruit, confirm, and freeze source-hashed scored development faults under new authorization.",
            "Review and freeze actual method implementations, instrumentation, budgets and stopping rules.",
            "Secure task-disjoint blind tasks under access control and a separate authorization.",
            "Document nonfaulty acquisition counts, invalid proposals and fault-type balance.",
        ],
        "frozen_experiment_protocol": False,
        "execute_any_candidate": False,
        "model_calls_authorized": False,
        "validation_heldout_access": False,
        "v3_execution_guard_unchanged": True,
    }


def review_gates(audit: dict) -> bytes:
    content = f"""# Phase 2G-D review gates, version 1

**Status: DESIGN PREPARATION VERIFIED, NOT A FROZEN OR EXECUTION-AUTHORIZED EXPERIMENT.**

## Completed source and infrastructure checks
- [x] Checked 13 predecessor artifact SHA-256 values before creating new output.
- [x] Recovered bounded `check_args()` domains from the source-hash-pinned oracle file.
- [x] Verified `ALPHABET` and ordered `PLANETS` from AST source inspection.
- [x] Audited exact seed overlap: {audit['exact_seed_witness_overlaps']} of 8 known calibration witnesses; affected task IDs: {', '.join(audit['overlap_task_ids'])}.
- [x] Documented a revised `registered_grammar_random` baseline; the earlier `uniform_domain_random` label was misleading.
- [x] Added pure reference-random, specification-boundary, and validity-preserving mutation generators with offline tests.
- [x] Preserved the original Phase 2F and Phase 2G-C draft files without modification.

## Study separation
- The eight known synthetic mutants and witnesses remain **calibration only**.
- Existing Phase 2F `seed_cases()` is not imported by new generator code or future scored search methods.
- A random chance collision with a published witness is not automatically discarded or considered leakage; log it.
- The current Phase 2G-D package does **not** implement or execute coverage-guided search.
- Validation and held-out data stay inaccessible; V3 is unchanged.

## Unresolved gates (BLOCK THE FINAL FREEZE)
- [ ] Recruit prospectively acquired faulty programs; the scored fault cohort is still zero.
- [ ] Verify prospective faults using a distinct approved, leakage-controlled oracle process; keep all acquisitions and attrition.
- [ ] Review actual search implementations, coverage instrumentation, sandbox limits and cost accounting.
- [ ] Freeze fault IDs, task mapping, source hashes, inputs policies, budget, code, seeds and stopping rules before scoring.
- [ ] Secure task-disjoint blinded evaluation tasks with distinct access controls and authorization.
- [ ] Ensure the eventual blind evaluation contains unseen task and fault families; report limitations if infeasible.

## No authorization
This output does not authorize new model acquisition, candidate or oracle execution, Docker runs, or validation/held-out access. Do not rerun Phase 2F or the completed Phase 2G witness run.
"""
    return content.encode("utf-8")


def build() -> tuple[dict[str, bytes], dict]:
    audit = preflight()
    content = {
        OUTPUT_NAMES[0]: canonical(domain_registry()),
        OUTPUT_NAMES[1]: canonical({
            "record_type": "PHASE2G_D_STATIC_LEAKAGE_AUDIT_V1",
            "status": "VERIFIED_EXACT_STATIC_OVERLAP_ONLY",
            "phase2f_oracle_sha256": PINNED["phase2f_oracles_v1.py"],
            "calibration_record_sha256": PINNED["results/phase2g/phase2g_mutant_witness_review_draft_v1.json"],
            "audit": audit,
            "no_seed_cases_import_in_generators": True,
            "restriction": "Never expose previous calibration witnesses or seed_cases as inputs to prospective scored method implementations.",
            "scope": "Exact matches only; does not prove no semantically similar leakage.",
            "no_execution": True,
        }),
        OUTPUT_NAMES[2]: canonical(generator_protocol()),
        OUTPUT_NAMES[3]: canonical(recruitment_statistics()),
        OUTPUT_NAMES[4]: review_gates(audit),
    }
    manifest = {
        "record_type": "PHASE2G_D_DESIGN_MANIFEST_V1",
        "status": "DRAFT_NOT_FROZEN_NOT_EXECUTION_AUTHORIZED",
        "predecessor_sha256": PINNED,
        "generator_source_sha256": sha(verified_read("phase2g_d_generators_v1.py")),
        "builder_source_sha256": sha(verified_read("phase2g_d_protocol_v1.py")),
        "design_outputs_sha256": {name: sha(payload) for name, payload in sorted(content.items())},
        "calibration_known_witnesses": 8,
        "exact_prior_seed_overlaps": 5,
        "scored_faults": 0,
        "candidate_executions_authorized": False,
        "final_protocol_frozen": False,
        "no_validation_or_heldout_access": True,
    }
    return content, manifest


def create() -> None:
    contents, manifest = build()
    outputs = list(contents) + [MANIFEST_NAME]
    for name in outputs:
        path = RESULT_DIR / name
        assert not path.exists() and not path.is_symlink(), f"Output already exists, refusing overwrite: {path}"
    assert RESULT_DIR.is_dir() and not RESULT_DIR.is_symlink(), "Expected existing Phase 2G results directory"
    for name, payload in contents.items():
        with (RESULT_DIR / name).open("xb") as out:
            out.write(payload)
        print(f"SHA256 {sha(payload)} {name}")
    manifest_payload = canonical(manifest)
    with (RESULT_DIR / MANIFEST_NAME).open("xb") as out:
        out.write(manifest_payload)
    print("PHASE 2G-D DESIGN: CREATED")
    print("DESIGN MANIFEST SHA256:", sha(manifest_payload))
    print("FINAL EXPERIMENT FREEZE: BLOCKED (scored fault cohort 0, blind tasks not secured)")
    print("No candidate/LLM/Docker/oracle execution.")


def verify() -> tuple[str, dict]:
    contents, manifest = build()
    for name, payload in contents.items():
        data = verified_read(f"results/phase2g/{name}")
        assert data == payload, f"Output content mismatch: {name}"
    manifest_payload = canonical(manifest)
    assert verified_read(f"results/phase2g/{MANIFEST_NAME}") == manifest_payload, "Manifest mismatch"
    assert manifest["scored_faults"] == 0 and manifest["final_protocol_frozen"] is False
    print("PHASE 2G-D DESIGN VERIFICATION: PASS")
    print("Tasks:", len(G.TASKS))
    print("New boundary categories:", sum(map(len, G.BOUNDARY_CATEGORIES.values())))
    print("Exact calibration seed overlaps:", manifest["exact_prior_seed_overlaps"])
    print("Scored development fault programs:", manifest["scored_faults"])
    print("DESIGN MANIFEST SHA256:", sha(manifest_payload))
    print("No model, Docker, oracle, candidate, or heldout execution.")
    return sha(manifest_payload), manifest


def snapshot() -> None:
    verify()
    assert not SNAPSHOT_DIR.exists() and not SNAPSHOT_DIR.is_symlink(), "Snapshot already exists; refusing overwrite"
    assert not SNAPSHOT_DIR.parent.is_symlink(), "Snapshot parent may not be symlink"
    assert not SNAPSHOT_DIR.resolve().is_relative_to(ROOT), "Snapshot must be outside project"
    names = [f"results/phase2g/{name}" for name in OUTPUT_NAMES + (MANIFEST_NAME,)]
    names.extend([
        "phase2g_d_generators_v1.py", "phase2g_d_protocol_v1.py",
        "test_phase2g_d_protocol_v1.py", "README_PHASE2G_D.md",
        "results/phase2g/phase2g_c_design_manifest_v1.json",
        "results/phase2g/phase2g_witness_validation_v1_report.json",
    ])
    payloads = {name: verified_read(name) for name in names}
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=False)
    inventory = {}
    for name, data in sorted(payloads.items()):
        dest = SNAPSHOT_DIR / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as out:
            out.write(data)
        assert sha(dest.read_bytes()) == sha(data)
        inventory[name] = sha(data)
    report = {
        "record_type": "PHASE2G_D_LOCAL_SNAPSHOT_MANIFEST_V1",
        "status": "DESIGN_ONLY_NOT_FROZEN_NOT_EXECUTION_AUTHORIZED",
        "evidence_file_sha256": inventory,
        "count": len(inventory),
        "design_manifest_sha256": sha(verified_read(f"results/phase2g/{MANIFEST_NAME}")),
        "note": "Local snapshot only, not immutable external or independently attested evidence.",
    }
    manifest_data = canonical(report)
    with (SNAPSHOT_DIR / "SNAPSHOT_MANIFEST.json").open("xb") as out:
        out.write(manifest_data)
    print("PHASE 2G-D DESIGN SNAPSHOT: VERIFIED")
    print("Location:", SNAPSHOT_DIR)
    print("Evidence files:", len(inventory))
    print("Snapshot manifest SHA256:", sha(manifest_data))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--preflight", action="store_true")
    modes.add_argument("--create", action="store_true")
    modes.add_argument("--verify", action="store_true")
    modes.add_argument("--snapshot", action="store_true")
    modes.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    if args.freeze:
        parser.error("FINAL FREEZE BLOCKED: scored fault cohort is empty; recruitment, independent verification, method review, and task-disjoint blind access remain pending. No files changed.")
    if args.preflight:
        audit = preflight()
        print("PHASE 2G-D READ-ONLY PREFLIGHT: PASS")
        print("Frozen predecessor hashes verified:", len(PINNED))
        print("Development tasks:", len(G.TASKS))
        print("Recorded calibration witness overlaps:", audit["exact_seed_witness_overlaps"])
        print("ALPHABET symbols:", audit["reviewed_alphabet_size"])
        print("No files written; no oracle/candidate/model/Docker execution.")
    elif args.create:
        create()
    elif args.verify:
        verify()
    elif args.snapshot:
        snapshot()


if __name__ == "__main__":
    main()
